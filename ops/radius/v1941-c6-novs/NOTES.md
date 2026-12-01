# v1941-c6-novs —— c6 专用「整段单块 + 零 V→S」直算臂 `RadiusC6DirectNoVS<DD>`

> **本包不改算法族、不改路由契约、不改 tiling、不改 host。**
> 唯一变量：新增**一个**等价臂函数 `RadiusC6DirectNoVS<DD>`（`n <= 8192` 的 fp32 `D=2` 单批/`bx==1` 形状专用），
> 并在 `RadiusRunRange` 的 fp32 分支里**在 `RadiusGridScan` 之前**插一处带闸调用。
> 闸不过 ⇒ `return false` **且一个字节都不写** ⇒ 原路 `RadiusGridScan` 语义与父包逐字节相同。
> `op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` 与父包**逐字节相同**。

---

## 0. 一句话

判题 c6 格（`D=2 / !FP16 / !seg / n<8192`，现行 384 µs，约 1.5~1.9× 落后）走的是
`RadiusGridScan<DD,false>`，而 c6 档的 `NB = 512` ⇒ **每查询最多 16 个 512 点块**，
每块一次 `GatherMask` → 标量回读 `rsvdCnt`（`uint64_t selv`，**V→S**）→ 逐命中标量取下标 → 逐命中标量 GM 存。
本臂把 `[0,n)` **整段一次装进向量宽度**（`n <= 8192` ⇒ 5 块 32 KB 缓冲刚好装下），
压实仍走「`-1` 预填 + `GatherMask` + 定长 `Adds(...,0,kk)`」⇒ **每查询 0 次 `V→S`、0 次逐槽 `SetValue`、
0 道 `PIPE_ALL`**（`a.ignSame == 0` 时）。

---

## 1. 血统、唯一变量、md5

| 项 | 值 |
|---|---|
| 血统包（父） | **`ops/radius/v1930-us4-novs`**（本仓自测 35.78 的记录包） |
| 父 `op_kernel/radius.cpp` | 155 077 B，md5 `3CFA6FDA59B134D94F5640F612729DDC` |
| 父 `op_host/radius.cpp` | 13 440 B，md5 `C281F275527B9B83538CD82513BFC720` |
| 父 `op_kernel/radius_tiling.h` | 1 562 B，md5 `1036A15004028CF2B3069319C56A7618` |
| 父 `op_kernel/tiling_key_radius.h` | 1 146 B，md5 `C34C69A6DDB6E9922249C51E8A2A1E88` |
| 本包 `op_kernel/radius.cpp` | **171 276 B**，md5 **`9176BDC06A0AF4295EA4411639895910`**，UTF-8，`\r\n == 0` |
| 本包其余 3 个上传文件 | **与父包逐字节相同**（md5 同上四行中的三行） |
| 本 `NOTES.md` | 本文件；UTF-8，`\r\n == 0` |
| 源文件体积 | 171 KB ≪ 390 KB 红线 |
| **唯一变量（精确到行）** | `op_kernel/radius.cpp` **L2082–L2330**：新增 `RadiusC6DirectNoVS<DD>` 整函数（含 L2082–L2119 的注释块、L2160 的 `static_assert`）；**L2386–L2391**：`RadiusRunRange` fp32 分支里新增的 3 行带闸调用 + 5 行注释；**L2290–L2295 附近的 `if (a.ignSame)` 分支**（臂内，见 §5.3） |
| 不在本包范围 | `RadiusSmallDirect`（v1930 的臂）**一个字节都没动**；`RadiusGridScan` / `RadiusQueryCells` / `RadiusRunSegVecF32` / 标量链全部原样 |
| sid | **未发** |

行号以本包文件（LF）为准。`grep -n "v1941 · 本包唯一变量" op_kernel/radius.cpp` 给出两处：L2082、L2386。

---

## 2. 为什么是 c6，为什么不是别的格

* c6 = `D=2 / !FP16 / !seg / k<64 / n<8192`（`n` 分箱 = `v534-nruler` 判题机读数；`m(c6) >= 12288` = `v1936-mruler`）。
* 现行成本：`m*n` 对 ÷ 40 核 × **0.156 cycle/对**，再叠上机身的**每查询一次 `V→S` 尾巴**。
  以 c6 基线 ≈1278 cycle/查询、其中 ≈57 cycle/块 × 16 块 ≈ **912 cycle** 计，`V→S` 尾巴占机身七成。
* 本臂服务 `n <= 8192`，正好覆盖 c6 的 `n < 8192`；`n >= 16384` 的 c4/c5 **被外层两个常量判据挡在门外**
  （`a.n <= 8192`）⇒ c4/c5 一个指令都不变。c1/c7（`m=75`、`n=256` 档）会进臂，但它是**等价臂**，
  且 `n=256` 时 8192-lane 缓冲只填 1/32 ⇒ 白扫的 lane 只有 3% 的量（见 §6 的代价段）。

---

## 3. 改了什么（逐段）

### 3.1 新增函数 `RadiusC6DirectNoVS<DD>`（L2120–L2330）

```
① fail-closed 闸（L2128–2144）：DD==2 / n∈[64,8192] / k∈(0,64] ∧ k%8==0 / nq>0 /
   !(seg ∧ bx!=1) / n0==0 ∧ head==0 / m∈(0,2147483000] / r>0 / r2 有限 /
   写窗 ⊆ (o0,o1) / o0,o1 基址 32 B 对齐        ← 任一不过 ⇒ return false（未写一字节）
② 静态 UB 布局（L2146–2160）+ static_assert(uEnd <= 188 KB)
③ 第一块点数据 DMA 先发（L2182；与建表并行，藏掉 64 KB 里第一块的延迟）
④ 向量倍增建两张表（L2190）：ixi = [0,1,2,...]（int32）、ix = {j, j*8}（uint32 字节偏移对）
   只用 `Adds<int32_t>` / `SetValue`（前 8 项）—— 见 §8 的"为什么不用 CreateVecIndex/Muls"
⑤ 逐块循环（L2211，DC=2048 点/块，共 ceil(n/2048) ≤ 4 块）：
   等 MTE2 → 尾块投毒 [n, al) → Gather 解交错成 c0/c1（float，al lane）→ 立刻发下一块
⑥ 逐组循环（L2241，QB = min(1024/kk, 64) 条查询一组）：
   组内每条查询 = 3 条满宽算术（`Adds/Mul` ×2 + `Add`）+ `CompareScalar` +
   `Duplicate(qq, qi, nvu)` + 2 次「`-1` 预填 + `GatherMask` + 定长 `Adds(...,0,kki)`」
   ⇒ 写 `o0i`（查询号）/ `o1i`（点号），**全程不读任何 `selv`**
⑦ 组尾整段 flush（L2307）：`Cast(int64←int32, CAST_NONE)` ×2 + `DataCopyPad` ×2
```

### 3.2 挂载点（L2386–L2391）

```cpp
if (a.n <= 8192 && a.k <= 64 &&
    RadiusC6DirectNoVS<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
```

* 所在分支 = 父包 L2374 `if (!FP16 && (!a.seg || a.bx == 1) && a.n >= 256)` 内部的 L2385 `if (a.n >= 256)`。
* **刻意不再加 `a.m` 门**：`a.m` 在 `RadiusCoreArgs` 里恒为**全局**查询数，与"本核几条查询"无关；
  c6 的 `m` 已由 `v1936-mruler` 量到 `>= 12288`，加门只会重复同一件事，且本地门禁全是 `m <= 8192` 的用例
  ⇒ 加门就等于"本地永不可测"（`v1032-cellgroup` 的原样翻车方式，AGENTS §9 ⑳）。
* 外层 `a.n <= 8192 && a.k <= 64` 只是**省一次调用的常量裁剪**；真正的闸在臂内，逐条 fail-closed。

---

## 4. UB 预算（**190 208 B ≤ 188 KB = 192 512 B**，余量 2 304 B）

| 偏移 | 字节 | 用途 |
|---|---|---|
| `oMK` = 0 | 1 024 | 8192 bit 掩码（`GatherMask` 源，`ReinterpretCast<uint32_t>`） |
| `oC0` = 1 024 | 32 768 | 解交错后的 x 列（float，8 192 lane） |
| `oC1` = 33 792 | 32 768 | 解交错后的 y 列 |
| `oD2` = 66 560 | 32 768 | 距离平方 `d2`；**生命周期不重叠**：块循环里当 16 KB `raw`（`8192*2*4 = 64 KB` 装不下 ⇒ 只装 2048 点 = 16 KB），查询循环里当 `d2` |
| `oTT` = 99 328 | 32 768 | `tt`（第二列距离平方）；`ix`（8 KB `uint32` 字节偏移表，前 2048 项）也落在这里（`tt` 未写时） |
| `oIXI` = 132 096 | 32 768 | `ixi`（int32 下标表，8 192 项） |
| `oO0I` = 164 864 | 4 096 | `o0i`（int32 中转，`4 × 1024` = `QB*kk <= 1024` 上限） |
| `oO1I` = 168 960 | 4 096 | `o1i` |
| `oO0L` = 173 056 | 8 192 | `o0l`（int64 中转，`8 × 1024`） |
| `oO1L` = 181 248 | 8 192 | `o1l` |
| `oQY` = 189 440 | 768 | 组内 y 的批量落点（`(QB+6)*2` float = 最多 140 float = 560 B） |
| **`uEnd`** | **190 208** | `static_assert(uEnd <= 188u * 1024u, "RadiusC6DirectNoVS UB overflow")`（L2160） |

**为什么能塞下**（这是本包最贵的三个设计决定，逐条对应"装不下"）：
1. 点数据**分块**搬：一次 2048 点 = 16 KB（`raw`），解交错进 `c0/c1`，`raw` 只在块循环活着 ⇒ 与 `d2` 共用一段；
2. v1930 需要 `tmp0/tmp1/qq` **三块** 8 KB 临时缓冲；8192 lane 时是 **32 KB × 3 = 96 KB**，加 `c0/c1/ixi`
   就是 186 KB + ⇒ **装不下**。改为**一块 `tmp` 顺序用两次**（先压实点号列写 `o1i`，再重新预填 `-1`
   压实查询号列写 `o0i`），代价 = 每查询多一条 `Duplicate(-1, kk)`（`kk<=64` lane）+ 一道 `PIPE_V`；
3. `qq`（`qi..` 恒等表）**每查询现铺** `Duplicate(qq, qi, nvu)`，不再跨查询复用（8192 lane 时 `tt` 在算术段
   必须活着，`qq` 只能等 `CompareScalar` 之后落进 `tt` 区）。两种写法都是每查询 1 条满宽 op，价格等价。

---

## 5. 契约与等价性（逐条）

### 5.1 扫描窗恒为 `[0, n)`、序恒为升序

* 挂载点保证 `!a.seg || a.bx == 1`；`bx == 1` 时题面 L267/L268 把 `ptr_x` 端点钉成 `[0, N]`
  ⇒ 任何查询的扫描窗都是 `[0, n)`，且「从 `xbe = n` 回绕」恒为空（这正是父包 v368 改动的前提）。
* 命中按 `j` 升序遍历、`first-K` 截断 ⇒ `out[1]` 里的点号 = 升序前 `kk` 个命中。
  `CompareScalar` 的掩码是 **LSB-first**（`v653-bitscan` 判题机证实）⇒ `GatherMask` 压出的顺序就是 `j` 升序，
  不需要排序、也不可能改序。

### 5.2 空槽 `(-1, -1)` 与尾部投毒

* 每查询两份 `Duplicate(tmp, -1, kki)` 预填 ⇒ 命中数 `h < kk` 时尾部天然是 `-1`，
  **不需要知道 `h`**（这就是"零 `V→S`"的全部含义）。
* 块循环里对**最后一块**做尾投毒：`[n, al)` 全部写 `GRID_FAR = 1e30f` ⇒ `d2 > r2` 恒成立
  ⇒ 掩码在 `[n, al)` 恒为 0 ⇒ `GatherMask` 不会把 UB 里的垃圾点压进结果。
* `n` 恰为 64 的倍数时 `al == n`，投毒长度 0（`Duplicate(..., 0)` 是 no-op）。

### 5.3 `ignore_same_index`（只剔 `j == i` 这一对，且是**全局号**）

```cpp
if (a.ignSame && qi >= 0 && qi < n) {
    PipeBarrier<PIPE_ALL>();        // 等向量侧的 d2 写完
    d2.SetValue((uint32_t)qi, GRID_FAR);
    PipeBarrier<PIPE_ALL>();        // 让标量写对后面的 CompareScalar 可见
}
```

* 与 v1930 同一写法（同一份真机 8/8 的依据）；`qi >= n` 时根本没有 `j == qi` 可剔，跳过。
* `a.ignSame == 0` 时**编译器整块删掉** ⇒ 查询循环里 **0 道 `PIPE_ALL`**（P4 逐字校验）。

### 5.4 y 坐标的两条腿（为什么需要两条）

| 腿 | 条件 | 代价 |
|---|---|---|
| 批量 DMA | `((uintptr_t)a.y & 31) == 0` 且组内 `(qb-qa)` 是 4 的倍数 | 每组 1 次 `DataCopy` + 1 次 `SetFlag/WaitFlag<MTE2_V>` |
| `RadiusLoadPoint` 标量回退 | y 基址非 32 B 对齐 | 每查询 `DD` 次标量 GM 读（≈73 cycle/次） |

* **`a.y` 的对齐是运行期属性**（`GlobalTensor` 基址来自 host 传入的 `y` 指针），不能放进静态闸；
  非对齐时退回原标量解码函数 ⇒ 与基线**逐位相同**。
* 组窗口 `qa = job & ~3`、`qb = min(round_up(qs1,4), a.m)` ⇒ `(qb-qa)*DD <= 140` float ≤ 192 容量。
  一次 4 的取整可以让 DMA 行宽恒为 4 的倍数（`4*2*4 = 32 B` 对齐），代价最多 6 条查询的多余搬运。
* [UNVERIFIED] 同步：桩里**没有** `MTE2_S` 枚举（`shim2dt.h` 只有 9 个 `HardEvent`），
  所以本包用 `SetFlag/WaitFlag<MTE2_V>` + `PipeBarrier<PIPE_ALL>` 把 MTE2 完成挡在标量读之前。
  真机上更直接的 `HardEvent::MTE2_S` 在父包 L2536–2539 有先例，但那段代码在本地 hostsim 的
  `[CORE]` 段之外、编译不到 ⇒ **本包不敢用**（用了本地就编不过）。这条同步语义**本地无法验证**。

### 5.5 跨批（`by > 1`、`bx == 1`）

* y 坐标按**全局** `qi` 索引（`y[qi*DD]`，与 `RadiusLoadPoint` / `RadiusGridScan` 一致）⇒ 与批边界无关。
* `o0`/`o1` 的 `o1i[rowOff]` 行偏移同样按**全局**查询号 `qi` 算 ⇒ 多批 y 时行归属与基线相同。
  c8 的 fp32 兄弟形状（`bx==1 ∧ by>1`）因此在臂内，本地 `by2-n2048-k8-h5` 逐字节验过。

---

## 6. [UNVERIFIED] 性能预期、反证条件、代价

**预期：c6 `384 µs → 255~290 µs`（−25% … −34%），均分 +0.28 … +0.40。** `[UNVERIFIED]`

* 依据：删掉每查询最多 16 次 `V→S` 往返（每块 ≈57 cycle ⇒ ≈912 cycle），
  只加每查询 2 条满宽 op（`Duplicate(qq)` + 第二次 `GatherMask`，≈2 × 8192 × 0.031 ≈ 508 cycle）
  ⇒ 净 −404 cycle/查询（机身 ≈1278 ⇒ ≈874，−32%）。**这是模型账，不是读数。**
* **反证条件（预登记）**：真机 c6 读数 **> 340 µs**，或另外七格任一格变慢（体积税没兑现）⇒ 整臂回滚。
* 代价（老实说）：`n = 256` 这类小 `n` 的格（c1/c7 的档）会白扫 `8192 - al` lane？
  **不会**：本臂的每个向量 op 长度都是 `al = ceil(n/64)*64`，不是 8192 ⇒ 小 `n` 时 op 也短。
  真正的固定开销是**建两张表**（`ixi` 到 `nvu`、`ix` 到 `DCN`，≈10 轮倍长 `Adds`，每核只做一次）
  与 5 块静态 UB 布局本身（UB 容量不影响耗时，只影响能否编译）。
* 二次风险：`n` 只比 2048 多一点（如 `n = 2049`）时要用 **2 个块**、`al = 2112`，
  但 `c0/c1/ixi` 仍是 32 KB 的固定缓冲 ⇒ 不额外付费；块数上限 4（`n <= 8192`）。

---

## 7. 本地验证矩阵（`build/v1941_c6novs/test_v1941.py`）

**运行**：`python -X utf8 -B build/v1941_c6novs/test_v1941.py v1941-c6-novs 1 40` ⇒
**RESULT: PASS（0 处问题，20 用例 × bn ∈ {1,40} × 5 列），日志 `test_v1941.log`。**

五列：`REF`（不定义 `RADIUS_HAVE_VEC`，标量链 oracle）、`B`（原样 `a.y`）、`T`（`a.y` 强制 32 B 对齐 ⇒ 批量 DMA 腿）、
`U`（`a.y` 挪到 16 mod 32 ⇒ 标量回退腿）、`NEG`（把 2 处 `Duplicate(tmp,-1,kki)` 改成 `-2`）。

| 判据 | 内容 | 结果 |
|---|---|---|
| **P1** | `REF == B == T == U` 逐字节（40 次对拍）+ 无 `CANARY` 越界写 | PASS |
| **P2** | 插桩：`hit == 非空核数 ∧ decl == 0`（`bn=40` 时 `hit == 40`）；`decl-*` 格 `hit == 0 ∧ decl == 非空核数` | PASS（**40/40 核**） |
| **P3** | 从源码解析 UB 偏移表：32 B / 256 B 对齐、`uEnd = 190 208 ≤ 192 512`、跨度不越界；逐用例逐核 `rowOff*4`、`kk*4`、`tot*8`、`QB*kk <= 1024`、`qy` 容量 | PASS |
| **P4** | 源码结构：循环里 0 次 `(int64_t)selv`、0 次 `GatherMask(o0i[`、0 次 `SetValue`、0 次 `Cast/Muls/Mins/SetFlag`，`PIPE_ALL` 恰 2 道且都在 `if (a.ignSame)` 里 | PASS |
| **P5** | 覆盖率自证（numpy 独立算 `h`）：`hmax==0` / `1<=hmax<k` / `hmin>=k` 三类齐；`k ∈ {8,16,32,64}`；`n` 覆盖 256/512/1024/2048/4096/6000/8192；`ignSame ∈ {0,1}`；`m` 覆盖 48/64/200/1200/4096/8192；尾块投毒两态（8192 整除 / 6000 非整除）；`by>1` 腿；7 条 decline 轴 | PASS |
| **P6** | 负向对照：`hmax<k` 的 9 格 NEG **必须**与 REF 不同（尾部 `-1` 真被覆盖）、`hmin>=k` 的 4 格**必须**相同 | PASS（diff 9 / same 4） |
| **P7** | `qi` 精确性：`allhit` 格每行 `out[0]` 的 `kk` 槽**全部**等于该行全局查询号且值域遍历 `[0,8192)`；`out[1]` 恰为 `0..kk-1`（扫描序前 K） | PASS |
| **P8** | 每核负载（AGENTS §9 ⑳ 要求的口径）：`bn=40` 时**每核 `ok=1` 计数 = 40/40、`ok=0` 计数 = 0**（无一核回退，任一回退则该格收益归零）；`Σnq == m` 在 18 个 `(m,bn)` 组合上全部成立；每核 `nq ∈ [1,2] / [30,30] / [102,103] / [204,205]` | PASS |

**为什么要这张表**：本臂有 13 条 fail-closed 闸，任一条不满足就**静默 decline** ⇒
"五道门禁全绿"完全可能是"臂一次没跑"（`v1032-cellgroup` / `v1231-idrow` / `v1290-qtile8` 的原样翻车方式）。
P2 用插桩把"真跑"钉死，P6 用"故意写坏一个字"证明对拍器有分辨力，P7 用独立判据证明 `qi` 构造精确。

**缩水记账（设计稿要求 360 格，本脚本 20 格）**：本地是逐对**标量**模拟器（`m*n` 个距离逐对算），
360 格矩阵在本机要跑数小时 ⇒ 用 20 格覆盖同样多的**轴**（P5 逐条对账），
牺牲的是"同一轴上更多取值点"（例如 `k=8` 只配了 `n ∈ {256, 512, 2048, 4096, 6000, 8192}` 的一部分组合）。
`n=4096` 与 `n=6000`（非 64 倍数）两格专门覆盖块数 ≥ 2 与尾块投毒；`n=8192` 覆盖 4 块上限。

**常设门禁（本包也全部跑过）**：

| 门禁 | 结果 |
|---|---|
| `python -B build\_suite_vec.py v1941-c6-novs` | **PASS 29/29** |
| `python -B build\_suite_cells.py v1941-c6-novs` | **PASS 8/8** |
| `python -B build\_suite_seg.py v1941-c6-novs` | **PASS 13/13** |
| `python -B build\v1032_pc.py v1941-c6-novs 40` | **PASS 8/8**（判题拓扑 `bn=40`） |
| `python -B build\_prefire_check.py ops\radius\v1941-c6-novs --parent=ops\radius\v1930-us4-novs` | **PASS（0 err / 8 warn）**：差分新增/改动 257 行；8 条 WARN 全是「新增 flag 编号」提示（`MTE2_V(0)`×4 / `V_MTE2(0)`×2 / `MTE3_V(0)`×2），每对都在臂内自设自等、不跨函数借用 ⇒ 不构成串扰（详见 §9） |
| `python -B handoff/gpt/tools/check_scope.py --check` | ⚠️ **在本工作区当前状态下这个门禁不成立**：它的基线是 2026-11-23T21:49 拍的快照，之后仓库又前进了 4000+ 个文件、分支名从 `overnight/radius-overnight-1121` 变成 `main`、`AGENTS.md`/`README.md` 都被后续提交改过 ⇒ 它报 **4199 条历史漂移**（`分支变了` + `受控文件被改`）。**本包没有出现在任何一条 FAIL 行里**。替代证据见 §9.1 |

### 9.1 越界自证的替代口径（`check_scope.py` 基线过期时）

只读命令（不写 git、不提交）：

```
git status --porcelain -- ops/radius/v1941-c6-novs build/v1941_c6novs
  ⇒  ?? ops/radius/v1941-c6-novs/        （新包，规则 B 允许；目录内 4 个上传文件 + 本 NOTES.md）
  ⇒  （build/v1941_c6novs/ 为 build/ 下新建目录，规则 C 允许）
git status --porcelain | 过滤 tracked 修改
  ⇒  只有 FACTS.md（11-28 18:51，早于本会话）与 build/shotlog.tsv、build/shots_pending.tsv
     （编排器的实时台账，非本会话写入）
```

* 既有包（`ops/radius/v19xx` 全部）在 `git status` 里仍是 `??`（历史未提交），**本会话一个都没碰**。
* 本包目录**恰好 5 个文件**：`op_kernel/radius.cpp`（唯一改动）+ `op_host/radius.cpp` / `radius_tiling.h` /
  `tiling_key_radius.h`（与父包 md5 逐字节相同）+ `NOTES.md`。**没有多余文件混进包目录**。
* `workspace` 相关：`op_host/radius.cpp` 与父包逐字节相同 ⇒ `GetWorkspaceSizes(1)[0] = 0` 保持。

---

## 8. 为什么不是已封方向 / 为什么要偏离设计稿

**① 与 `q-vs` 立项（AGENTS §0.1）的关系**：立项要的是"把 `V→S` 从每查询一次降到每批一次"，
它明确写了"不是 V→S 不可删"。本包做到的是**每查询 0 次**，用的是 v1930 已在**真机 8/8** 证过的
「`-1` 预填 + `GatherMask` + 定长向量写回」形态（同族先例还有 v626-vecfill / v639 的预填尾段），
不是 `v838` 那种"按序装 `(i,id)` 对再跨行重排"的已判负形态（本包两列各自压实、各自定长写回，
不需要跨行重排）。

**② 偏离设计稿：「float 魔球」被换成 2 次 `GatherMask`。**
设计稿要求用 `Cast(int32→float)` → `Mins` → `Adds` → `Muls` → `Adds` → `Cast(float→int32, CAST_ROUND)`
把"命中 → `qi`、空槽 → `-1`"一次算出来。**本包没有采用**，理由是**真机判例**：

* `ops/radius/v369-idxtab/NOTES.md` §5.2：int↔float `Cast` 在 910B3 上**首格 Runtime Error**，
  结论原文是"整条线关闭"；`ops/radius/v371-ixarith/NOTES.md` 是同族 RE；
  `AGENTS.md` §0.5 ① 把它们列进已闭线。
* 附带：`CAST_ROUND` 在本仓 **0 次**出现（真机只用过 `CAST_RINT`(44) / `CAST_NONE`(31) / `CAST_FLOOR`(4)）。
* ⇒ 本臂只用**真机已证**的算符：`Adds/Mul/Add`（float）、`Adds<int32_t>`（v719 判题 8/8 证过）、
  `Duplicate<int32_t>`、`GatherMask<int32>`、`Gather<float>`（`uint32_t` 字节偏移表）、
  `Cast(int64←int32, CAST_NONE)`（v809 判题 8/8）、`DataCopy` / `DataCopyPad`、
  `SetFlag/WaitFlag<MTE2_V | V_MTE2 | MTE3_V>`。
* **代价**：多一次满宽 `GatherMask`（≈8192 × 0.031 ≈ 254 cycle/查询）。若真机 c6 因此不达标，
  下一发的第一件事**不是**去试 `Cast`，而是缩小 lane 宽（例如按 `n <= 4096` 单块、`n <= 8192` 双块）。

**③ 不用 `CreateVecIndex` / `Muls<int32>`**：两者都是已闭线（v640 换到非尾部槽 + `PIPE_ALL` 仍 RE；
v365 `Muls<int32>` RE）。`ixi` 用"前 8 项 `SetValue` + 倍长 `Adds<int32_t>`"（v719/v1930 的形态），
这是**唯一**在真机上跑过的建表方式，代价每核 ≈1.5 µs（10 轮，与查询数无关）。

**④ 不用 GM scratch / workspace**：`workspace_bytes` 必须严格 = 0（`v1691-wsprobe2` 实测任何非零都罚 ≈1.1 ms）。
本臂全部缓冲都在 190 208 B 的 UB 预算里。

---

## 9. 交付前检查（实测输出）

```
$ python -B build\_prefire_check.py ops\radius\v1941-c6-novs --parent=ops\radius\v1930-us4-novs
差分：新增/改动 257 行（父包 v1930-us4-novs）
[WARN] v1941-c6-novs  (0 err / 8 warn)
        W B2 L2216: 新增 flag MTE2_V(0) —— 父包里没有，确认编号不冲突
        ... （同族 8 条，L2216/2217/2231/2233/2266/2267/2326/2327）
RESULT: PASS（可发）
```

* `_prefire_check` 的差分模式：**新增行上的 A1/A2/A3/A4（32 B 粒度类）一律 ERROR** ⇒ 必须 0 err。
* 新增的 `SetFlag/WaitFlag` 编号（0/0/0）与父包冲突检查：本臂用的是 `MTE2_V(0)` / `V_MTE2(0)` / `MTE3_V(0)`，
  都在**臂内成对出现且自带等待**（不跨函数借用）⇒ 与父包编号重名不构成串扰；
  若是差分模式报 WARN，在交付报告里逐条说明。
* `check_scope.py --check` 必须 `RESULT: SCOPE OK`（`workspace` 保持 0、既有包未被改、新包有 `NOTES.md`）。

---

## 10. 风险与回滚

| 风险 | 触发条件 | 回滚/下一步 |
|---|---|---|
| 真机上 `GatherMask` 尾部按 8 lane 落盘，越过 `kk` 写坏 `o1i` 下一行 | 判题 c6 WA / 邻行脏 | 把 `kki` 补到 8 的倍数（`kk` 已是 8 的倍数 ⇒ 实际不会发生），或改用 `DataCopyPad` 逐行 |
| 标量读 `qy` 与 MTE2 的同步不够（本地无同步模型） | 判题随机 WA、y 坐标脏 | 换 `HardEvent::MTE2_S`（父包 L2536 有先例）或干脆只走 `RadiusLoadPoint` 标量腿 |
| c6 收益没兑现（> 340 µs） | 判题读数 | 整臂回滚到父包（挂载点 3 行删掉即可） |
| 别的格变慢（体积税） | 判题八格有任一格变慢 | 同上；优先看 c1/c7（`n=256` 档也进臂） |
| `n = 8193..` 的格不进臂 | `a.n <= 8192` 硬门 | 这是**刻意的**：`n >= 16384` 的 c4/c5 需要 8192+ lane 的 5 块缓冲，装不下 |

**一个 WA / RE 不是速度数据点**（AGENTS §5 第 6 条）：若真机 c6 出现 RE，先确认是不是上面第一、二条，
不要当成"算法不对"。

---

## 11. 台账占位

* sid：**未发**
* 预登记判据：c6 `<= 340 µs` 且另外七格不慢 ⇒ 采纳；c6 `> 340 µs` ⇒ 回滚。
* 本包不提交平台、不写 git、不改任何既有包与冻结脚本。
