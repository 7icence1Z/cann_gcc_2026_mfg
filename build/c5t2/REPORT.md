# v2554-c5t2 · T=2 查询合并（B 档）—— 结果报告

> 结论：**机制已实现、语义正确、门全绿，但在 c5 真实形状上触发 0 次 ⇒ 判「池宽不是 c5 的欠账」，
> 本线关闭，本包不发炮。** 下面是五件交付。

## 1. 包名 / 体积 / md5

| 项 | 值 |
|---|---|
| 包 | `ops/radius/v2554-c5t2` |
| `op_kernel/radius.cpp` | **352 365 B**，**6 267 行**，md5 **`7ab775a468cb89fa21174bfd3e67ede2`** |
| `op_host/radius.cpp` | 22 801 B |
| `op_kernel/radius_tiling.h` | 1 562 B |
| `op_kernel/tiling_key_radius.h` | 3 430 B |
| **四文件合计** | **380 158 B**（< 399 360 B） |
| 基线 | `v2523-c4dbl`，kernel `4fa010aeff5dc90dec3d899bebf56e37` / 6 215 行 / 349 317 B |
| `workspace_bytes` | 0（未动） |

## 2. 改了什么（before / after）+ UB 布局

**唯一变量**：`RadiusCellExact<DD>` 的内层循环，`DD==3` 时才可能走合并分支。

**before**（每查询一条链，`al` 宽）：

```cpp
for (int d=0; d<DD; ++d) {
    auto v = d ? u.term : u.dist;
    Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);   // 1
    PipeBarrier<PIPE_V>();
    Mul(v,v,v,al);                                      // 2
    PipeBarrier<PIPE_V>();
    if (d) { Add(u.dist,u.dist,v,al); }                 // 3
}
CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);       // 4
GatherMask(...); /* tie 攒批 + 逐命中标量写回 */
```

**after**（两条相邻查询合成 `2·al`，仅在 `2*al <= 4096 && qq+1<rem && counts(q+1)!=k` 时）：

```cpp
Adds(u.dist,      u.packed(0), -u.ys.GetValue(q),  al);   // A 的 d0
Adds(u.dist[al],  u.packed(0), -u.ys.GetValue(qb), al);   // B 的 d0（后半幅）
Mul (u.dist, u.dist, u.dist, 2*al);                       // ← 一条 2·al
for (d=1..2) {
    Adds(u.term,     u.packed(d), -u.ys.GetValue(d*512+q),  al);
    Adds(u.term[al], u.packed(d), -u.ys.GetValue(d*512+qb), al);
    Mul (u.term, u.term, u.term, 2*al);                   // ← 一条 2·al
    Add (u.dist, u.dist, u.term, 2*al);                   // ← 一条 2·al
}
CompareScalar(u.mask, u.dist, a.r2, CMPMODE::LE, 2*al);   // ← 一条 2·al
// 尾巴（GatherMask/tie/写回）提成 RadiusCellExactOne<DD>()，A、B 各调一次：
//   A: 掩码 mk[0]，命中槽 u.hits[0]；B: 掩码 mk[al>>5]，命中槽 u.hits[al]
```

每对 18 op → 12 op（−33%），但**只在门内**；`hitQq[hitCnt]=qq` 仍用批内下标（B 是 `qq+1`），
tie 8 槽、`DataCopyPad`、`counts` 回写语义逐条保留。抽尾巴是**逐字节复制**（只加参数 `qq/count/i`）。

**UB 布局：无改动**（简报的"源副本 13.7 KB / 偷 3.7 KB"不必要——`Adds` 的源是同一份
`u.packed(d)`，两条查询只是标量不同，直接写 `dist` 的两半）：

| 缓冲区 | 基线 | 本包 |
|---|---|---|
| `dist` 104K / 4 096 f | A 的累加器 | A 在 `[0,al)`，B 在 `[al,2al)` |
| `term` 120K / 4 096 f | 平方临时 | 同上（d>0 的平方临时 + 累加） |
| `mask` 152K / 512 B | `al` bit | `2·al` bit（A 低半、B 高半） |
| `hits` 136K / 4 096 | 命中槽 | A 用 `[0]`，B 用 `[al]` |
| 其余（`work/rows/ys/counts/i32/o0row/o1row/tie/dmsk`） | — | **完全不变** |
| `static_assert`（`… <= 192512`） | 5 条 | **5 条，一字未改** |

## 3. 三条门 + 变异

| 门 | 结果 |
|---|---|
| `build\v2202_suite\run_suite.py v2554-c5t2` | **34/34 PASS**，`RESULT: PASS`（编译 21.13 s） |
| `build\uslean2\harness_uslean32.py v2554-c5t2 --bns=40` | **102/102 PASS**，逐核 `ok=B/B`、`Σnq==m`、`cov=OK` |
| `build\halfgate\run_suite_half.py v2554-c5t2` | **编译失败——父包 `v2523-c4dbl` 同一条报错**（shim 的 `CompareScalar` 掩码类型不符），对本次改动**零判别力**，不算 PASS 也不算回归 |

**变异自证**（把 B 的 `Adds` 落点改回 `u.dist`，即"只写前 `used` 条"）：
探针 verdict **仍是 OK** ⇒ 门不变红 ⇒ 按纪律记 **"本机零覆盖，判题机赌"**。
比零覆盖更强的是**机制零触发**：见 §4 的代码律。

## 4. Δµs / Δ均分（四步公式）

c5 现状（`v2523-c4dbl`）：`t=200.35 µs`，`tbest=58.199 µs`。

- 现状：`t/tbest = 3.4425 → ln = 1.23634 → ÷0.405465 = 3.0492 → +1 = 4.0492 → 100÷ = 24.696 分`
- 若 B 档满额兑现（`176 µs`）：`3.0241 → ln = 1.10662 → ÷0.405465 = 2.7291 → +1 = 3.7291 → 100÷ = 26.816 分`
  ⇒ 单格 **+2.12 分**，均分 **+0.265**（这就是 B 档的理论上限，也是预登记 `−12% ⇒ 成功` 的价）。

**实测触发 0 次 ⇒ `Δt = 0.00 µs` ⇒ `Δ均分 = 0.000`。** `[UNVERIFIED]`：本机无 NPU，判题机读数
只有发炮才有；但"0 次触发"是**计数器 + 代码律**双证据，不是估计。改成 `capacity=2048` 去强逼合并
会把 flush 次数翻倍（每 flush 的 Q=8 `Duplicate/Cast/DataCopyPad` 固定成本另算），本包没测、不建议。

### 为什么 0 次（`build/c5t2_probe.py`，c5 形状 `n=61440,m=1515,D=3,k=64,f16,r=42`）

```
golden OK；[Exact 入口] 次数=34 Σused=134768 isLast=1 used>2048=34 合并分支=0
[门分解] iter=2711 skip=1118 c1=4 c2=3 c3=0
[used]   min=2720 p50=4008 max=4088        # 2·al ∈ [5504, 8192]，门是 ≤4096
```

1. **中途 flush 的 `used` 恒 > 2048**：L2178 `if (used > u.packet)` 才探 `count`，L2184
   `count>0 && used+need>u.capacity` 才 flush ⇒ `used ∈ (2048, 4096]` ⇒ `2·al ≥ 4224 > 4096`
   ⇒ **合并门按构造永不成立**。
2. **`used ≤ 2048` 的档位根本不进这条函数**：无 flush 时 L2221 `fastOk && cleanSinglePass` 直接进
   `RadiusCellExactFast`（T=4 攒批）；池宽冗余在那一档**已经被吃掉**。
3. **flush 后的收尾慢路**里绝大多数查询 `count==k` 被跳过（`skip=1118/2711`），未满查询是孤立的
   ⇒ 相邻可并对 `c3=0`（4 次窄迭代里 3 次过前两关，全卡在"下一条已满"）。

## 5. 最大的风险

**结论成立依赖两个常量**：`u.packet=2048`、`u.capacity=4096`（`RadiusCellUB`，本包未改）。
若判题机血统里 `capacity` 被放大到 ≥ 8 192（4·al 放得下），则 §4 的结构性否决失效、需重测；
反过来，只要 `capacity` 真是 4 096，**任何夹具密度下 B 档都拿不到收益**——这不是覆盖率问题。
第二风险是 +3 048 B / +52 行的**纯税**：机制既然 0 次触发就不该发炮；若要保留代码作证据，
必须**明确标"不发炮"**，不许当候选包混进队列。
