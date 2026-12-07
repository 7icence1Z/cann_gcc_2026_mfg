# `v1231-idrow` 实现规格 —— burst 臂命中槽的「4 槽向量落盘」

**给实现代理的指令。这是规格，不是建议。凡是本文件没写的，一律不许改。**

---

## 0. 一句话

在 `RadiusGridScan` 的 **burst 臂**上，把「每命中 2 次 UB `SetValue`」换成
「**全局下标向量化 + 按 4 槽为单位的 `Cast` 向量写 + 每个（查询,块）至多 6 次标量边界写**」。
不碰扫描序、不碰掩码、不碰路由、不碰非 burst 臂。

---

## 1. 血统与编号

- 父包：`ops/radius/v940-c2vec`，内核 `op_kernel/radius.cpp`，**134 063 B / 2 201 行**，
  md5 `3FDCDA816CE866E4E122719D2524F237`，crc32 `4CE34977`。判题最佳分 33.595（榜 #7）。
- 新包：`ops/radius/v1231-idrow`（整目录复制，**只改 `op_kernel/radius.cpp`**；
  `op_host/*`、`tiling_key_*`、`*_tiling.h` 必须与父包**逐字节相同**）。
- 内核写出必须是 **LF**（`\r\n` 计数 = 0），**控制字符计数 = 0**。

## 2. 为什么这不是已闭方向（先读，别自己另想）

| 旧结论 | 为什么本包不在它里面 |
|---|---|
| `v381/v382/v383/v384` 写端三连全负 | 它们做的是「改变落盘*时机/窗口*」，**没有一次把逐命中标量写换成向量写** |
| `v649-outprefill` / `v650-coldprefill` 关掉「空槽预填」族 | 它们动的是**尾槽**（`kk-cntq` 个 `-1`）。本包不动尾槽：burst 臂的 `-1` 铺底已由 `v626` 一次 `Duplicate` 做完（`radius.cpp` L1127–1134） |
| `v653-bitscan` 判「每 32 段一次 `GatherMask` + `PIPE_ALL` 不是成本项」 | 它测的是**压实**（`GatherMask`），本包不动压实，动的是**压实之后的取出** |
| `v1035-celltailvec` c4 WA | 它的失败点在**跨查询的 `V_MTE3` 握手**（512 轮异步、flag id 0 复用）。本包**不加任何 `V_MTE3` 握手**：chunk 末尾先用 `PipeBarrier<PIPE_ALL>()` 收口再走原有的 `S_MTE3(0)` |
| `c3x` 判「32 B 落点墙不可越」 | 它假定落点 `cntq*8` 任意。本包**只写 4 的倍数槽**（4 槽 × 8 B = 32 B，正好一个粒度单位），边界残余 ≤3 槽走标量 ⇒ 墙被结构性绕开 |

## 3. 关键事实（都已核过，直接引用）

1. `RadiusGridSink`（L916–926）：`Put(s,vi,vj)` 做 `u0.SetValue(s-ubase, vi)` 与 `u1.SetValue(s-ubase, vj)`。
   调用点 `RadiusPut2(sk, a, qrow + cntq, qi, g, …)` L1337/L1343 ⇒ **`vi = qi`（查询全局号，常量）、`vj = g`（点全局号）**。
2. `s = qrow + cntq`，`qrow = (qbase+q)*kk`，`ubase = sbase = qbase*kk`
   ⇒ **槽内偏移 `t = q*kk + cntq`**。`bs` 守卫（L1111–1114）已保证 `sbase*8 % 32 == 0`、`nslot*8 % 32 == 0`，
   而判题机 `a.k % 8 == 0`（`RadiusQueryCells` L1691 的 `a.k & 7` 守卫）
   ⇒ **`kk % 4 == 0` ⇒ 行首 `q*kk` 恒 4 的倍数。**
3. **所以只要 `cntq % 4 == 0`，`t` 就是 4 的倍数 ⇒ `t*8 % 32 == 0` ⇒ 向量写合法。**
4. burst 臂的空槽 `-1` 由 L1127–1134 的 `Duplicate<int32_t>((int32_t)-1, 2*nslot)` 对 `u0/u1` 的 int32 视图**整段铺好**
   （这就是本仓**真机 8/8 Pass 跑过的**「`Duplicate<int32>-1` + `ReinterpretCast<int64>` 造 int64 负一」形态）。
   ⇒ **本包不需要写任何尾槽代码**：向量写只覆盖 `[cntq, cntq+nh)`，那正是命中槽；其余槽仍是铺底的 `(-1,-1)`。
5. `GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8…, true, nvu, {1,1,0,0}, selv)`（L1277）取出的
   `sel[r] = hit_r * (DD*4)`（L1272–1276 的注释），逐命中要再 `/ (DD*4)` 还原块内下标 ⇒ **每次命中一次除法**。
6. `oIX`（L967）= **`NB*4` 字节的保留空槽**，原恒等表 `ixs` 的地址，**v427 删了表但保留了槽**（L1001 注释）
   ⇒ 它现在是**死地址，可以直接拿来放恒等表**。
7. `v719-tabdouble` 判题 **8/8 Pass**，其内核 L1151 `Adds(ixi[L], ixi[0], (int32_t)(L*st), m8)`
   ⇒ **运行期偏移作 dst 的 `Adds<int32_t>` 真机可用；`Adds<int32_t>` 是活的。**
8. 局部 shim 已有 `Cast(LocalTensor<int64_t>, const LocalTensor<int32_t>&, RoundMode, int32_t)`（L1411–1414）。

## 4. 改动清单（四处，按顺序）

### 改动 A —— 新增恒等表 `ixi`（放进 `oIX` 那个死槽）

在 `oIX` 定义之后（L967 附近）加一行别名（**不新增 UB，不移动任何既有槽**）：

```cpp
    LocalTensor<int32_t> ixi(TPosition::VECCALC, (uint32_t)oIX, (uint32_t)NB);   // [v1231] 恒等表，占用 v427 留下的死槽
```

在造表段（L1078–1087 那个 `{ … }` 块之后、`PipeBarrier<PIPE_ALL>()` L1089 之前）加：

```cpp
    // ===== [v1231 · 本包唯一变量之一] 恒等表 ixi[e] = e，8 个种子 + 倍长 Adds<int32_t> =====
    //   为什么要它：GatherMask 的 src 原来是字节偏移表 ix（ix[e] = e*(DD*4)），取出后每命中要除以 DD*4
    //   才能还原块内下标。换成恒等表后 sel[r] 直接就是下标，省掉逐命中一次除法（判题机 DD*4 ∈ {8,12}，
    //   折成乘-移位，但仍是每命中一条标量算术）。
    //   Adds<int32_t> 是唯一被真机证明可用的 int32 向量算术（v719-tabdouble 8/8 Pass，L1151 同位同形）。
    //   官方 Arange 文档自述其内部就是「8 个 SetValue 种子 + 倍长 Adds」⇒ 本形态有官方背书。
    if (ntab >= 8u) {
        for (uint32_t e = 0; e < 8u; ++e) { ixi.SetValue(e, (int32_t)e); }
        PipeBarrier<PIPE_V>();
        for (uint32_t span = 8u; span < ntab; span *= 2u) {
            const uint32_t cnt = ((ntab - span) < span) ? (ntab - span) : span;
            Adds(ixi[span], ixi, (int32_t)span, (int32_t)cnt);
            PipeBarrier<PIPE_V>();
        }
    } else {
        for (uint32_t e = 0; e < ntab; ++e) { ixi.SetValue(e, (int32_t)e); }
    }
```

> ⚠️ `Adds(dst, src, scalarValue, calCount)` 的第 3 参是**标量值**（不是地址），第 4 参是元素数。
> `ixi[span]` 是运行期偏移切片 —— 与 `v719` L1151 的 `ixi[L]` 同形，**照抄，不许改成 `LocalTensor(…)` 裸构造**。

### 改动 B —— 新增两张**小**临时表（**只新增 2 048 B，不是 `NB*4`**）

**关键算术（先读懂再写）**：向量写的元素数 `nhx = min(nh, kk - cntq)`，而 `kk = a.k ≤ 256`
⇒ **`nhx ≤ 256` 恒成立** ⇒ 两张临时表各只需 **256 个 int32 = 1 024 B**，与 `NB` 无关。
（不要照 `NB*4` 去开，那会平白多占 8 KB UB。）

在 `oIX` 的 `cur` 累加之后紧接着加（沿用本函数既有写法 L967 那种 `cur = … & ~63u`）：

```cpp
    const uint32_t oG   = cur; cur = ((cur + 2048u + 63u) & ~63u);   // [v1231] 2 x 256 int32 临时（gall / qi32）
```

同处加两个视图：

```cpp
    LocalTensor<int32_t> gall(TPosition::VECCALC, (uint32_t)oG, 256u);        // g[r] = nbase + sel[r]
    LocalTensor<int32_t> qi32(TPosition::VECCALC, (uint32_t)(oG + 1024u), 256u);  // 常量查询号
```

**UB 预算核算（必须自查并在 NOTES 里写出数字）**：新增 = **2 048 B**。
父包 UB 峰值 164 608 B ⇒ 新峰值 **166 656 B**，远低于 L989 的 `ubEnd > 188*1024` 闸门。
**不许动 188 KB 那道闸，也不许动 `NB`。**

### 改动 C —— 新增分支门 `rowOK`（**fail-closed**）

在 `for (int64_t q = 0; q < nq; ++q)`（L1233）**之前**，chunk 内算一次：

```cpp
            // ===== [v1231] 4 槽向量落盘的门。全部为真才走新路；任何一条为假 ⇒ 逐字节回 v940 的逐命中标量写。
            const bool rowOK = sk.burst && (!a.seg) && (!a.ignSame) && (!segGate) &&
                               (a.k > 0) && (a.k <= 256) && ((a.k & 3) == 0) && (ntab >= 8u);
```

> 为什么排除这四种（写进 NOTES 时要逐条说）：
> ① `!sk.burst`：没有 UB 行缓冲，无处向量写；
> ② `a.seg`（多批）：`nbase` 与 `ptr_x` 的映射不同，`g` 的全局号要另算 —— v1 不碰；
> ③ `a.ignSame`：自剔除现在是逐命中 `if (g == qi) continue`，向量域还没做；
> ④ `segGate`：那段有自己的 `sel`/`ixseg` 逻辑（L1320–1330）；
> ⑤ `a.k > 256` / `a.k & 3`：行首对齐与 `Duplicate` 长度上限；
> ⑥ `ntab < 8`：种子不足 8 个，倍长退化成标量循环，不值。

### 改动 D —— 命中写盘：`u0`/`u1` 都走 4 槽向量写

**只改 `!segGate && !a.ignSame` 那条既有分支的循环体**（`v940` L1340–1345 的 `else` 那半边）。
把该循环体整体替换为：

```cpp
                        if (rowOK) {
                            // ---- [v1231] 命中槽 4 槽向量落盘 ----
                            //   sel[r] 现在是 ixi 取出的**块内下标**（改动 E 换了 GatherMask 的 src）
                            //   g[r] = nbase + sel[r]，一次向量算完；再按 4 槽为单位 Cast 进 u0/u1。
                            //   边界：先补到 4 对齐（≤3 次标量），再整批 Cast，再补尾部（<4 次标量）。
                            const int64_t nhx = (nh < (kk - cntq)) ? nh : (kk - cntq);
                            if (nhx > 0) {
                                Adds(gall, sel, (int32_t)nbase, (int32_t)nhx);
                                PipeBarrier<PIPE_V>();
                                const int64_t hd = (int64_t)((4 - (cntq & 3)) & 3);
                                const int64_t h1 = (hd < nhx) ? hd : nhx;
                                for (int64_t r = 0; r < h1; ++r) {
                                    RadiusPut2(sk, a, qrow + cntq, qi,
                                               (int64_t)gall.GetValue((uint32_t)r), a0, b0, a1, b1);
                                    ++cntq;
                                }
                                int64_t done = h1;
                                const int64_t m4 = ((nhx - done) / 4) * 4;
                                if (m4 > 0) {
                                    const uint32_t t = (uint32_t)((int64_t)(q * kk) + cntq);
                                    Cast(sk.u1[t], gall[(uint32_t)done], RoundMode::CAST_NONE, (int32_t)m4);
                                    Duplicate(qi32, (int32_t)qi, (int32_t)m4);
                                    PipeBarrier<PIPE_V>();
                                    Cast(sk.u0[t], qi32, RoundMode::CAST_NONE, (int32_t)m4);
                                    PipeBarrier<PIPE_V>();
                                    cntq += m4; done += m4;
                                }
                                for (; done < nhx; ++done) {
                                    RadiusPut2(sk, a, qrow + cntq, qi,
                                               (int64_t)gall.GetValue((uint32_t)done), a0, b0, a1, b1);
                                    ++cntq;
                                }
                            }
                        } else {
                            …（原 v940 该分支的循环体，逐字不动）…
                        }
```

**四条必须写进 NOTES 的说明：**

1. **`u0` 的尾槽不用回填。** 向量写只覆盖 `[cntq, cntq+m4)`；burst 臂在 L1127–1134 已把整段 `2*nslot` 个 int32 铺成 `-1`，
   `u0` 行 `[cntq+m4, kk)` 仍是铺底值 ⇒ **不需要任何尾槽代码**。这是本包比 `v1035` 简单一个量级的原因。
2. **`m4` 是 4 的倍数、`t` 是 4 的倍数 ⇒ `t*8 % 32 == 0`**（4 槽 × 8 B = 32 B，正好一个写粒度单位）。
   这条是**结构性**的，不靠"基址恰好对齐"。`kk % 4 == 0` 由 `rowOK` 的 `(a.k & 3) == 0` 保证，`q*kk % 4 == 0` 随之成立。
3. **`Cast` 的 `m4 = 0` 时不许调用**（已用 `if (m4 > 0)` 挡住）；`m4 == 0` 只会发生在 `cntq` 已 4 对齐且 `nhx < 4`。
4. **`gall.GetValue` 是标量读**，只在头尾至多 6 次/（查询,块），不是逐命中 —— 别把它写成逐命中循环。

**⚠️ 若 `Cast(dst_runtime_offset, …)` 在本仓找不到先例，改用等价的 `Adds`/`DataCopy` 形态时要先问 `lead`，
不许自己发明第三张表。**（先例：`v719-tabdouble` L1151 `Adds(ixi[L], …)` 是运行期偏移作 **dst**，
但那是 `Adds` 不是 `Cast`；`Cast` 的运行期偏移 `dst` 本仓**没有先例** —— 这是本包唯一未证机制，必须在 NOTES 里标 `[UNVERIFIED]`。）

### 改动 F —— chunk 收尾的屏障

原 L1372–1373 的 `SetFlag<HardEvent::S_MTE3>(0); WaitFlag<…>(0);` 只保证**标量**写完。
新增的向量写要在它**之前**收口，所以改成：

```cpp
        if (bs) { PipeBarrier<PIPE_ALL>(); }   // [v1231] 向量写到 MTE3 的收口；不许用 V_MTE3 握手（v1035 死因）
        SetFlag<HardEvent::S_MTE3>(0);
        WaitFlag<HardEvent::S_MTE3>(0);
```

`PipeBarrier<PIPE_ALL>` 每个 chunk 一次（`nq*kk ≤ WSLOT = 4096` 槽），不在逐查询路径上 ⇒ 代价可忽略。
**不许把它放进 `for (q)` 循环里。**

### 改动 E —— `GatherMask` 的源换成恒等表

L1277：

```cpp
                    // [v1231] src 从字节偏移表 ix 换成恒等表 ixi ⇒ sel[r] 直接是块内下标（rowOK 时为真；
                    //   !rowOK 时仍用 ix，保持与父包逐字节相同）。
                    if (rowOK) {
                        GatherMask(sel, ixi, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);
                    } else {
                        GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);
                    }
```

`rowOK` 是 `const bool`，编译期不一定能量化成常量，所以这是**运行期二选一**，两条路径都编进去。
⇒ 那 `!rowOK` 分支里 L1288–1345 的 `/ (DD*4)` 必须**保持不变**（它配 `ix` 才对）。

---

## 5. 预登记判据（`NOTES.md` §6 必须原样写进去）

| 格 | 预期 | 反证条件 |
|---|---|---|
| **c3** | `69.754 → 46~54 µs`（`−23%~−34%`） | `c3 > 60 µs` ⇒ 机制未兑现 |
| c1 | `8.850 → 8.4~8.8` | `不动或变慢` ⇒ 未兑现 |
| c7 | `8.983 → 8.5~8.9` | 同上 |
| c6 | `385.774 → 370~386` | `> 386` ⇒ 未兑现 |
| c4/c5 | **不动**（cells 臂，不走这段） | 任一变动 >2% ⇒ 路由判错，整包作废 |
| c2/c8 | **不动**（`a.seg` 被门排除） | 任一变动 >2% ⇒ 门判错 |

**单一机制**：`u1` 的 4 槽向量落盘（+ 恒等表这个**已证**的支撑件）。
**若真机 `c3` 落进区间但 `c4/c5` 也动了 ⇒ 先查路由，不许当收益报。**

## 6. 收益重算（开发前必须先看这一节）

**计账口径必须是「净量」，不是「新增量」**：边界那几次 `RadiusPut2` 原来也要付，只有被向量化掉的那部分才是净省。

- 旧：`22 cycle × nhx`（命中链实测单价，`qvs` / `c6x` 两份报告一致）
- 新：`22 × (h + p)` + 固定开销 `≈ 80 cycle`
  （`Adds` 10 + 2 `Cast` 20 + `Duplicate` 10 + 2 `PipeBarrier<PIPE_V>` 10 + 启动残余 30）
- `h = (4 - (cntq & 3)) & 3 ∈ [0,3]`、`p = (nhx - h) mod 4 ∈ [0,3]`，均值各 1.5 ⇒ `h + p ≈ 3`
- **净省 = 22·(nhx − 3) − 80**，盈亏分界 `nhx ≈ 6.6`

| 格 | 每（查询,块）命中 `nhx` | 净省/（查询,块） | 块/查询 | 每查询净省 | `q` | 新 `T` | δ 均分 |
|---|---|---|---|---|---|---|---|
| **c3** | ~30 | **+514** | 2.14 | **+1100** | 3636 → 2536 | 6.633+44.0=**50.6** | **+1.16** |
| c1/c7 | ~20 | +294 | 1 | +294 | 1081 → 787 | — | +0.2~0.3 |
| c6 | ~12 | +118 | ≈1.0 | +118 | 525 → 407 | 6.633+ … | +0.15 |
| c2/c8 | ~14 | +162 | 1 | +162 | — | — | —（被 `a.seg` 门排除） |
| c4/c5 | 不走本段 | 0 | — | 0 | — | — | 0 |

**⇒ 预期均分 `+1.2 ~ +1.7`，其中 c3 占 70%+ 。**

**⚠️ 为什么不能把固定开销再压：** `Duplicate`→`Cast` 两步是因为 `u0` 要写常量 `qi`；
想省掉它就得在块循环外预铺 `u0`，但那会覆掉布底的 `-1`（见 §4 改动D 第 1 条）。
**不许为此自创第三张表。**

**⚠️ 强制要求：`rowOK` 里再加一条运行期条件 `nhx >= 8`**（不是编译期门）。
命中太少时走新路是亏的，而它在 `selv` 里已经算得出来 ⇒ **不增任何开销**。

## 7. 门禁（缺一不许交）

```
python -B build\_suite_vec.py v1231-idrow            # 29/29
python -B build\_suite_cells.py v1231-idrow          # 8/8
python -B build\_suite_seg.py v1231-idrow            # 13/13
python -B build\_golden_cmp.py v940-c2vec v1231-idrow # 8/8 逐字节相同（本包改了输出路径，必须自己另证语义）
python -B build\v1032_pc.py v1231-idrow 40           # 8/8（bn=40，AGENTS §9 红线 ⑳）
python -B build\_prefire_check.py ops\radius\v1231-idrow --parent=ops\radius\v940-c2vec
python -B build\hostwin\host_syntax_check.py
```

**⚠️ `_golden_cmp` 若报不一致，先查是不是 A 列（`RADIUS_HAVE_VEC` 未定义）也走了新路 —— 新路只在向量臂，A 列必须逐字节不变。**

**还要写**：`build/v1231_cov.py` —— 报告 8 个 `_suite_cells` 用例 + 29 个 `_suite_vec` 用例里
**`rowOK` 为真的条数**，并逐条打印为什么被排除（`burst` / `seg` / `ignSame` / `segGate` / `k` / `ntab`）。

**`NOTES.md` 必须有**：血统 md5、唯一变量（文件+行）、§2 的「为什么不是已闭」五条、§4 的门排除理由六条、
§5 预登记表、§6 收益算式、§7 门禁输出、`[UNVERIFIED]` 标注、反证条件。
