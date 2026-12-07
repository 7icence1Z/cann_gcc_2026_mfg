# armroute —— 活臂路由：`RadiusRunRange` 分派链 / cells 臂结构 / `armWorth` / 八格落点

> **血统**：`ops/radius/v2523-c4dbl/op_kernel/radius.cpp`
> `349317 B` / `6215 行` / md5 `4FA010AEFF5DC90DEC3D899BEBF56E37`；
> `op_host/radius.cpp` `22801 B` / md5 `3A9117F4CBEC71B55C9DC38203ABCD38`。
> 行号一律**本包**口径（`read` 工具 / raw-LF）。**只读分析：没有建包、没有发炮、`ops/radius/**` 一个字节未改。**
>
> **前置结论（本文件不再复核，直接引用）**：`RadiusGlobalCSR`（L4210）的格循环（L4942）在八个判题格里**一次都没跑**
> ——`v2526-c4abs-fill`（L5146 之后无条件 `continue`）8/8 Pass 且精度全 1；`v2528-csrprobe`（函数顶 `return false`）
> 八格 µs 全在窗口内。**⇒ CSR 不是活臂，本文只解"CSR 回退之后谁认领"。**

---

## §1 Q1'：`RadiusRunRange` 的完整分派链（逐条原文 + 行号）

入口两个：

| 行 | 形态 |
|---|---|
| **L3602–3605** | `RadiusRunRange(const RadiusCoreArgs &a)`：一行转调 `RadiusRunRange<DD,FP16,SMALL_US,USE_CSR>(a, a.q0, a.q1, 0, INT64_MAX, 0, INT64_MAX)`（全张量盒） |
| **L3607–3616** | `RadiusRunSegs(a, s0, s1)`：对 `s0`/`s1` **各调一次** L3505 的七参版，盒来自 `s0.a0/b0/s1.a0/b1` |
| **L3504–3506** | 真正的机身：`template <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false> ... RadiusRunRange(a, qs0, qs1, a0, b0, a1, b1)` |

**`Process` 实际走 L3607 的 `RadiusRunSegs`**（**L5996** `if (d3) { RadiusRunSegs<3,true,SMALL_US,USE_CSR>(args_,s0,s1); } else { RadiusRunSegs<2,true,...>; }`、**L5998** 为 fp32 孪生行 —— 即 `DD` 也是运行期 `d3` 分派，不是又一层模板），
⇒ 八格每一核都**带盒**进 L3505；`a0/b0` 的真值由 L5904/L5918 两条分支给出（`off==0` ⇒ `(0, e)`；`off!=0` ⇒ 相位窗口）。**这条对 cells 是真门，见 §2。**

### 1.1 七级阶梯（逐字）

| 序 | 行 | 判据原文 | 臂 | `if constexpr` / 运行期门 |
|---|---|---|---|---|
| ① | **L3508–3510** | `if constexpr (SMALL_US) { if (RadiusSmallDirect<DD, FP16>(a,qs0,qs1,a0,b0,a1,b1)) { return; } }` | `RadiusSmallDirect`（定义 L2312） | 编译期常量 **`SMALL_US`**：ms 四格 = `0` ⇒ **整块不编进 ms 实例** |
| ② | **L3511–3516** | `if constexpr (!SMALL_US) { bool armWorth = ((float)a.n*(0.156f-6.0f/128.0f)-1400.0f-(float)a.n*128.0f/(float)a.m) > 0.0f; if (a.bx==1 && a.by==1 && armWorth && RadiusQueryCells<DD,FP16>(a,qs0,qs1,a0,b0,a1,b1)) { return; } }` | **cells 臂 `RadiusQueryCells`**（定义 **L2188**） | 编译期 **`!SMALL_US`**；运行期 `bx==1 ∧ by==1 ∧ armWorth` + 函数内 L2191–2193 九项门 |
| ③ | **L3517–3520** | `if constexpr (!SMALL_US && (!USE_CSR \|\| (!FP16 && DD == 2))) { if (RadiusUbDirect<DD,FP16>(...)) { return; } }` | `RadiusUbDirect`（定义 **L2961**） | 编译期 **`!SMALL_US`** ∧（**`USE_CSR==0`** ∨ **`DD==2 ∧ !FP16`**）⇒ **fp32/D=2 两格（c4/c6）即使在 `USE_CSR=1` 实例里也编着**；函数内 L2963 `if constexpr (DD != 2 \|\| FP16) return false;` |
| ④ | **L3521–3523** | `if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) { if (RadiusRunSegVec<DD,FP16>(...)) { return; } }` | `RadiusRunSegVec`（fp16 版）/ 其 fp32 孪生 `RadiusRunSegVecF32`（定义 **L2268**，体内 **L2286** 逐批回 `RadiusGridScan<DD,false>`） | 纯运行期；`!seg` 的格全跳过 |
| ⑤a | **L3524–3532** | `if constexpr (!FP16) { if ((!a.seg \|\| a.bx==1) && a.n>=256) { if constexpr (!USE_CSR) { if (RadiusTile4Scan<DD,false>(...)) { return; } } if (RadiusGridScan<DD,false>(...)) { return; } RadiusVecGateScan<DD>(...); return; } }` | `RadiusTile4Scan`（**L1264**）→ `RadiusGridScan`（**L819**）→ `RadiusVecGateScan`（**L452**） | 编译期 **`!FP16`**、**`!USE_CSR`**（只管 Tile4）；运行期 `(!seg ∨ bx==1) ∧ n≥256` |
| ⑤b | **L3533–3541** | 同形，`FP16` 版：`RadiusTile4Scan<DD,true>`(L3536) → `RadiusGridScan<DD,true>`(L3538) → `RadiusVecGateScanHalf<DD>`(L3539) | 同上 fp16 形态 | 编译期 **`FP16`**、**`!USE_CSR`** |
| ⑥ | **L3544–3547** | `if (!a.seg && a.qblk > 0) { RadiusRunRangeBlocked<DD,FP16>(...); return; }` | `RadiusRunRangeBlocked`（**L423**） | 运行期；**n<256 才会到这里**（⑤ 的 `n>=256` 之下） |
| ⑦ | **L3548–3598** | `int64_t b = 0; ... for (int64_t i = qs0; i < qs1; ++i) { ... RadiusScanQuery<DD,FP16>(...) }`（**L3596**） | `RadiusScanQuery`（**L198**）逐查询标量 | 兜底 |

⭐ **⑤a/⑤b 两支都以 `return;` 收尾（L3531 / L3540）** ⇒ 只要 `n>=256` 且 `(!seg ∨ bx==1)`，**⑥⑦ 永不执行**。判题八格全部 `n>=2048`
（c6 最小 `n≈1960`）⇒ **⑥⑦ 对八格是死码**。

### 1.2 每条臂的"第二层判据"（能不能让某格落空）

| 臂 | 内部第二层门（会让调用方 `return false` ⇒ 继续往下走） |
|---|---|
| `RadiusSmallDirect` L2312 | L2340–2344：`(!seg ∨ bx==1 ∨ segA)` ∧ `n∈[64,2048]` ∧ `kk∈(0,64]` ∧ `nq>0` ∧（`kk&7==0` 或 `entryFull`）∧ `r>0 ∧ r2≤FLT_MAX` ∧ `m<16777215`；**`segA` 硬编码 `false`（L2337）**；L2350–2354：`kk8==kk ⇒ nq≤16`，否则 `tot8=nq·kk8≤1024`；L2355–2360：`kk&7==0 ∧ !fastW ⇒ false`；L2361–2363：`fastW` 时 `p0/p1` 需 32 B 对齐 |
| **`RadiusQueryCells` L2188** | **L2191–2193（九项合一）**：`m∈[512,65536]` ∧ `n∈[1024, 0x1000000]` ∧ `k>0 ∧ (k&7)==0` ∧ `r>0 ∧ r2≤FLT_MAX` ∧ **`(o0 & 63)==0`** ∧ `a0==0 ∧ a1==0 ∧ b0≥slots ∧ b1≥slots`；L2204：32 个采样点任一坐标越 `±1e30` ⇒ false；L2232：`!spread`（三轴都退化）⇒ false |
| **`RadiusUbDirect` L2961** | L2963 编译期 `DD!=2 ∨ FP16` ⇒ false；L2964 `x&31`；**L2965–2966 `(o0&63) ∨ (o1&63)`**；L2967 `seg ∨ bx!=1 ∨ by!=1`；L2968 **`ignSame`**；L2969 `r2 < 1e29f`；**L2973 `n<512 ∨ n>8192`**；**L2974 `kk<=0 ∨ kk>32`**；L2975 `mm<=0`；L2978 `a0==0 ∧ b0==0 ⇒ return true`（接缝放行）；**L2979 `(kk & 7) == 0 ⇒ false`** |
| `RadiusTile4Scan` L1264 | L1266 **编译期 `DD != 2` ⇒ false**；L1274 `n∉[1024,65536]`；L1275 `kk∉[8,512] ∨ (kk&7)!=0`；L1276 `nq<1`；L1277 `seg ∨ ignSame`；L1278 `bx!=1 ∨ by!=1`；L1279 `head!=0 ∨ n0!=0`；L1280 `r/r2`；L1281 `m∉(0,16777215]`；L1285 盒哨兵；L1286–1290 四处 32 B 对齐（`sbase/nslot/x/y/o0/o1`）；**L1295 `kk > 32 ⇒ false`** |
| `RadiusGridScan` L819 | L853 `ubEnd > 188*1024 ⇒ false`（UB 布局定值，形状无关 ⇒ 恒过）；L906（仅 `NRC_GM_PLANE` 编着）。**没有形状门 ⇒ 对八格恒 `return true`** |
| `RadiusVecGateScan` L452 / `Half` L587 | ⑤a/⑤b 的兜底，恒定收尾（不返回 bool） |

---

## §2 Q2'：cells 臂 `RadiusQueryCells` 的完整结构（今晚唯一值钱的未知）

### 2.1 循环嵌套与每一个常量（含行号）

```
L2188  RadiusQueryCells(a, qs0, qs1, a0, b0, a1, b1)        // 两层外的 9 项门在 L2191-2193
L2194  const int nc = (a.n > 32768) ? 40 : 80;              // ★格数：n 大 ⇒ 40 格，n 小 ⇒ 80 格
L2196-2198  width[3]：DD=3 → {5,4,  nc==40?2:4}             //   D=3: 5×4×2=40 / 5×4×4=80
                      DD=2 ∧ nc==80 → {10,8,1}              //   D=2: 10×8×1 = 80 格（[v1760] 10x8 方正网格）
                      DD=2 ∧ nc==40 → {8,5,1}               //   D=2: 8×5×1 = 40 格
L2200-2209  for s in 0..31：采样 32 条查询（RadiusLoadPoint，步长 (m-1)/31），得 lo/hi[3]；任一坐标越 ±1e30 ⇒ false
L2210-2231  每轴：step=(hi-lo)/width；对 32 个样本按 width 直方图找峰（L2216-2221），
            peak>16 ⇒ 用样本分位点重切 cuts[d][b]（L2224-2230）⇒ **非均匀切分**（自适应于查询分布）
L2232       if (!spread) return false;                      // 三轴全退化 ⇒ 不认领
L2233-2247  一次性建表：RadiusCellUB u; stride 对表（u.slab/2 次 SetValue，L2235-2238）、
            serial 斜坡（8 个 SetValue + log2(slab) 次 Adds，L2239-2244）、DD==2/3 解交错掩码（L2245-2247）
L2248  for (int cell = 0; cell < nc; ++cell) {              // ★第 1 层：格
L2249      int64_t ticket = (int64_t)cell * a.m / nc;       // 格 → 查询区间的等分点（[v732] 不要求 2 的幂）
L2250      if (ticket < qs0 || ticket >= qs1) { continue; } // 只认领自己负责的那几格
L2252      for (epoch = 0; epoch < a.m; epoch += 65536) {   // ★第 2 层：epoch（65536 = 行号 uint16 上界）
L2254          int size = RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);   // 建本格行表
L2255          for (int first = 0; first < size; first += 512) {                      // ★第 3 层：512 条一组
L2256              RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512?size-first:512);
L2260  PipeBarrier<PIPE_ALL>(); return true;
```

**常量表**（每个都给行号）：

| 常量 | 值 | 行 | 含义 |
|---|---|---|---|
| `nc` | `n>32768 ? 40 : 80` | **L2194** | 格数（与 `blockDim=40` 无关，是**每核内部**的空间格数） |
| `width[3]` | `{10,8,1}` / `{8,5,1}` / `{5,4,2}` / `{5,4,4}` | **L2196–2198** | 每轴格数（≈方格化） |
| 采样数 | **32** | L2200/L2202 | 建切分用的查询样本 |
| 峰阈值 | `peak <= 16` ⇒ 保持等分 | L2223 | 16/32 = 一半样本落在同一桶才算"聚簇" |
| `slab` / `packet` / `capacity` | `2048 / 2048 / 4096` | **L1683** | 点块长度 / 单格候选池初容量 / 池总容量 |
| `rows` | 8192 × `uint16` | **L1702** | 行号表（每格最多 8192 条查询/epoch） |
| `counts` | 512 | **L1704** | 每查询命中计数 |
| `o0tie/o1tie` | 256/256 `int64` → 512 槽 | **L1706–1709** | 写回行缓冲 |
| epoch | **65536** | L2252 | 行号用 uint16 存 ⇒ 每 epoch 至多 65536 条查询 |
| 组宽 | **512** | L2255 | 一次 `RadiusCellGroup` 处理的查询数 |
| `Tb` | `min(4, 4096/al)` | **L1934–1936** | 精确复核时一次铺几条查询进同一条宽向量 op |

### 2.2 每格 / 每查询要付的结构化操作（`RadiusCellGroup`，L2071–L2185 逐行）

| # | 层 | 操作 | 行 | 次数 |
|---|---|---|---|---|
| 1 | 每（格,epoch,512 组） | `for (st = 0; st < a.n; st += slab)`——**把整个点集扫一遍** | **L2103** | `ceil(n/2048)` 次块 |
| 2 | 每块 | `RadiusCellLoad`（点面 DMA 进 UB） | L2106 | 1 次/块 |
| 3 | 每块 | 点到盒距离**clamp 形式**：`Maxs/Mins/Sub/Mul/Add` × DD，**5·DD 条向量 op + 每轴 4 道 `PipeBarrier<PIPE_V>`** | **L2108–2119** | D=2 ⇒ 9 op；D=3 ⇒ 14 op |
| 4 | 每块 | `Adds(serial, st)`（下标斜坡） | L2120 | 1 |
| 5 | 每块 | **`CompareScalar(dist, r2, LE)` 一次覆盖 `al` 个点** | **L2121** | 1 ← **这就是 cells 的全部收益来源** |
| 6 | 每块 | 容量探测 `GatherMask(count)`（仅 `used > packet` 才做） | **L2126–2129** | 0 或 1 |
| 7 | 每块 | 压实：`GatherMask × (DD+1)`（3 个坐标面 + 1 个下标面） | **L2155–2158** | DD+1 = 3 或 4 |
| 8 | 每块 | 候选池 8 对齐补齐（标量 `SetValue`，≤7 点） | L2162–2165 | ≤7·(DD+1) 次 |
| 9 | 每格尾 | 精确复核：`RadiusCellExactFast`（L2170，`fastOk ∧ cleanSinglePass`）或 `RadiusCellExact`（L2174） | L2168–2176 | 1 或多次（池溢出时中途 flush，L2132–2135） |
| 10 | 每查询（Fast 路） | `Tb` 条查询铺进宽 op：`Adds/Mul/Add` 链 + `CompareScalar` + **`GatherMask`/行** + `Duplicate(-1)` 清零 + `PipeBarrier` | **L1966–2009** | 每 `Tb` 条查询一轮 |
| 11 | 每查询（写回） | `RadiusCellExact`：`DataCopyPad(g0, u.o0tie[...], kk*8)` 一行一次 | **L2060–L2062** | 1 次 `DataCopyPad`/查询（**不是每候选一次**） |
| 12 | 收尾 | 未写满的槽按查询逐槽标量填 `-1`（`a.o0[slot+j]=-1`） | **L2180–2183** | 仅 `!writtenAll` |

### 2.3 与 `RadiusGlobalCSR` 的**根本差别**（一句话）

**CSR 把点集按格"物理重排一次"**（全局 `cOff/qOff` 前缀 + 逐格 3×3 邻域装填 + 整池排序，L4396–L5146），
之后每格只碰**自己那池点**（`O(n + Σ池)`，装填/排序是跨格一次性工作）；
**cells 不重排点**，`RadiusCellGroup` 在**每一个格**里都把**整个点集**扫一遍（L2103 `st < a.n`），
靠"盒距离 + 一次 `CompareScalar` 覆盖 `al` 个点"把候选压出来，再逐查询精确复核（L2170/L2174）。
⇒ **CSR = 一次 O(n) 重排 + N 次局部扫描；cells = N 次全点集扫描 + 每格一次块级掩码。**
cells 相对稠密扫描省掉的正是"每查询一次掩码"（dense 是 `m/40` 条查询各扫 `n` 点），
所以它的价是 `0.109 cycle/(查询·点)` 而非 `0.156`（`armWorth` 的 `6/128` 就是这个差，见 §3）。

### 2.4 核对 `build/armgap/REPORT.md` 的说法「一套通用机身 + 逐格 tiling 常数」

**成立，但要改一个词。** `RadiusQueryCells` 源码上确实**只有一套机身**：三层循环（格 L2248 / epoch L2252 / 512 组 L2255）
的形状与 `nc`、`width[]`、`epoch`、`512` 全部无关；**逐格变化的不是"tiling 常数"而是"数据驱动的切分"**——
`cuts[d][b]`（L2230）来自**本次输入的 32 个查询样本**、`bin[3]`（L2251）来自格号、`ticket`（L2249）来自 `cell·m/nc`。
唯一"逐格 tiling"发生在 `RadiusCellExactFast` 的 `Tb = min(4, 4096/al)`（L1934–1936），而 `al` 由 `slab=2048` 取整得到（L2105），
**对同一次调用是常数**。⇒ 说法应改成「**一套通用机身 + 每个格换一份由查询分布算出的切分 + 全格共用的 `Tb`**」。
（另有一条 `armgap` 没写的结构事实：`nc` 只由 `n` 决定，`n ≤ 32768 ⇒ nc=80`——**判题 c4（n≥16384）与 c3、c5 的 `nc` 由 n 落在 32768 的哪边决定，不是常数**。）

---

## §3 Q3'：`armWorth` 判据（原文 + 常数 + 每格符号）

**原文（L3512–3513，逐字）**：

```cpp
        bool armWorth = ((float)a.n * (0.156f - 6.0f / 128.0f) - 1400.0f
                         - (float)a.n * 128.0f / (float)a.m) > 0.0f;
```

**判定与返回在 L3514–3516**：`if (a.bx==1 && a.by==1 && armWorth && RadiusQueryCells<...>(...)) { return; }`
⇒ **cells 认领成功后 `return` 直接结束本核的 `RadiusRunRange`，不再落任何别的臂**（L3515 是 `return;`，
不是 fall-through）。中途任何一刻 `RadiusQueryCells` 返回 false ⇒ 继续 ③④⑤。

**每个常数的来历**：

| 数 | 值 | 含义 |
|---|---|---|
| `0.156f` | 0.156 | **稠密扫描（`RadiusGridScan`）实测价**：cycle /（查询 · 点）。本项目反复反解出的同一个数（`FACTS.md §17.1/§23`） |
| `6.0f / 128.0f` | 0.046875 | cells 省掉的价：**每 128 个点省 6 条向量算术**（≈6 cycle / 128 点 / 查询） |
| `0.156 − 6/128` | 0.109125 | **cells 的残余价**：cycle /（查询 · 点） |
| `1400.0f` | 1400 | cells 的**每查询固定建表价**（32 点采样 L2200–2209 + 每轴直方图/重切 L2216–2230 + `stride/serial/deint` 表 L2234–2247） |
| `128.0f · n / m` | — | cells 的**一次性 `O(n)` 建表价**（`RadiusCellRows` 建行表 + 盒距离首扫）按 `m` 条查询摊开 ⇒ 落在每个点上的价钱；**`m` 越大越便宜 ⇒ 这一项是 `armWorth` 对大 `m` 敏感的唯一来源** |

等价写法（两边 ×`m`，量纲变成总 cycle）：`0.156·m·n`（稠密） vs `0.109125·m·n + 1400·m + 128·n`（cells）。
⇒ **cells 只在 `m` 足够大时划算**：`m* = 128n / (0.109125·n − 1400)`。

| 格 | `n` | `armWorth` 符号 | 翻转阈值 `m*` |
|---|---|---|---|
| **c3** | ≈17515 | `m=346` ⇒ `1911.4 − 1400 − 6480.7 = −5969` **负** | `m* = 128·17515/(17515·0.109125−1400) = 4385.3` ⇒ **`m ≥ 4386` 才为正**（`m` 未测） |
| **c4** | `[16384, 24576)` | **符号取决于未测的 `m`** | `n=16384` ⇒ `m* = 5392.6`；`n=24575` ⇒ `m* = 2452.9` ⇒ **`m ≳ 2453–5393` 才为正**（随 `n` 在箱内移动） |
| **c5** | `[57344, 65536)` | **符号取决于未测的 `m`** | `n=57344` ⇒ `m* = 1510.9`；`n=65536` ⇒ `m* = 1458.4` ⇒ **`m ≳ 1459–1511` 才为正** |
| **c6** | ≈1960 | **恒负**：`1960·0.109125 − 1400 = −1186.1`，第三项 `−250880/m` 亦负 ⇒ **任何 `m>0` 都不可能翻正** | **不存在** ⇒ c6 永远进不了 cells，与 `m` 无关 |

⚠️ 报告口号「cells 臂的成本 = 建候选 26% / 精确复核 18% / 标量写回 56%」（千域云 910B2）是**另一台机器**的分账；
判题机上逐命中 2 次标量存只值 39.3 cycle/查询 ⇒ 写回**不是**判题机瓶颈（`FACTS.md §23 ④`）。

---

## §4 Q4'：每格一行判定表

**前提（逐格写死的形状）**：ms 四格 `SMALL_US=0`（host L64–65 `wide_axis`）、`bn=40`（host L105 + §4(b)）、`!seg`（`bx=by=1`）。
`USE_CSR` 由 host L104–113 的 `csr_shaped` 决定，**它只决定"CSR 编不编进这个 TU"，不决定运行期进不进**。

| 格 | 形状（`n` / `k` / dtype / D / seg / bn） | 最终臂（函数 + 行号） | 该臂主循环行号 | 依据（行号） |
|---|---|---|---|---|
| **c3** | `n≈17515` / `k≥64`（8 的倍数才被 `Process` 送去 CSR）/ **fp16** / **D=2** / `!seg` / `bn=40` | **`RadiusGridScan<2,true>`（调用点 L3538，定义 L819）**；若它返回 false ⇒ `RadiusVecGateScanHalf<2>`（L3539） | **L961**（查询块，`QM=512`）→ **L1003**（`rot` 两段）→ **L1006**（点块，`NB=2048`） | cells 被 `armWorth<0` 挡（L3514，`m=346`）；`UbDirect` 编译期 `FP16` 排除（L2963）；`SegVec` 被 `!seg` 挡（L3521）；`Tile4Scan` 被 **L1295 `kk>32`** 挡（`k≥64`）；落到 L3535–3539 的 fp16 支 |
| **c4** | `n∈[16384,24576)` / `k≥64` / **fp32** / **D=2** / `!seg` / `bn=40` | **①`RadiusQueryCells`（L3515，定义 L2188）** 若 `armWorth>0`（需 `m ≳ 2453–5393`，**未测**）∧ `k%8==0` ∧ `o0&63==0` ∧ `a0==0,b0≥slots`；**②否则 `RadiusGridScan<2,false>`（L3529）** | cells：**L2248**（格）→ **L2252**（epoch）→ **L2255**（512 组）→ **L2103**（每格全点集扫）；网格：L961/L1006 | `UbDirect` 被 **L2973 `n>8192`** 恒挡（`n≥16384`，与 `m` 无关）；`Tile4Scan` 被 **L1295 `kk>32`** 恒挡；`USE_CSR=1` 时 L3526 的 `if constexpr (!USE_CSR)` 连 Tile4 都不编 |
| **c5** | `n∈[57344,65536)` / `k≥64` / **fp16** / **D=3** / `!seg` / `bn=40` | **①`RadiusQueryCells`（L3515）** 若 `armWorth>0`（需 `m ≳ 1459–1511`）∧ `k%8==0` ∧ `o0&63==0`；**②否则 `RadiusGridScan<3,true>`（L3538）** | cells：同 c4（`width={5,4,2 或 4}`，L2196）；网格：L961/L1006 | `UbDirect` 编译期 `DD!=2` 排除（L2963）；`Tile4Scan` 编译期 `DD!=2`（**L1266**）；`armWorth` 是 c5 唯一会翻的门 |
| **c6** | `n≈1960` / `k∈{17,31}`（`k<64`）/ **fp32** / **D=2** / `!seg` / `bn=40` | **①`RadiusUbDirect`（L3519，定义 L2961）** 若 `o0&63==0 ∧ o1&63==0 ∧ !ignSame ∧ n∈[512,8192] ∧ kk≤32 ∧ (kk&7)!=0`；**②否则 `RadiusGridScan<2,false>`（L3529，此档 `NB=512`）** | UbDirect 体内 `Tb = 8` 批量点块 × 逐查询（批量档见 **L3150**「`Tb = 8` 批量 512 档早退预扫」）；网格：L961/L1006（`NB=512`，L822–823） | cells 恒负（`n·0.109125 < 1400`）；`Tile4Scan` 被 **L1275 `(kk&7)!=0`** 恒挡；`UbDirect` 的三条形状门（`n≤8192`、`kk≤32`、`kk&7!=0`）**恰好为 c6 设计**（L2973 注释「c6 判题机分箱 n < 8192（v534-nruler）」） |

**µs 四格（`SMALL_US=1`，仅作对照）**：`n∈[2048]` 量级 ⇒ 先试 `RadiusSmallDirect`（L3509，门 L2340–2354）；不过则
`UbDirect` 编译期死（L3518 的 `!SMALL_US` 假）、`SegVec` 条件（c2/c8 有 `seg` 才进，L3521）、
最终 **`RadiusGridScan<DD,{false,true}>`（L3529/L3538）**，不存在 Tile4 之外的第二候选。

### 4.1 c3 到底去哪了（专节，因为 `m=346` 把 cells 与 CSR 一起排除了）

c3 的五条门逐个读下来，**只有一条能挡它，而且不是 `m`**：

1. `SMALL_US=0` ⇒ ①`SmallDirect` 整块不编（L3508）；`SMALL_US=1` 的判据要求 `n≤2048`（L2340）⇒ 就算编了也挡。
2. ②cells：`armWorth(c3) = −5969 < 0`（L3514）⇒ **跳过**。即使 `m` 真的大到 `≥4386`，
   `RadiusQueryCells` 的 L2191 还要 `m≥512`、L2192 还要 `k%8==0` 与 `o0&63==0`——**未测的量不止一个**。
3. ③`UbDirect`：**L2963 `if constexpr (DD != 2 || FP16) { return false; }`** ⇒ fp16 格**编译期**就被砍死，与形状无关。
4. ④`SegVec`：`!seg` ⇒ 跳过（L3521）。
5. ⑤b（fp16 支，L3533–3541）：`(!seg ∨ bx==1) ∧ n≥256` 成立 ⇒
   - **L3536 `RadiusTile4Scan<2,true>`**：`DD==2` 过（L1266）、`n∈[1024,65536]` 过（L1274，`17515`）、
     `kk∈[8,512] ∧ kk&7==0` 过（L1275，若 `k=64`）、`!seg ∧ bx=by=1` 过（L1277–1278）、`head/n0==0` 过（L1279）
     —— **唯一挡它的是 L1295 `if (kk > 32) { return false; }`**。
     ⇒ **`k(c3) > 32`（`K≥64` 的普查事实 ⇒ 恒真）⇒ Tile4Scan 不认领**；
     但若 `k(c3) ≤ 32`（与 `K≥64` 普查矛盾），c3 会在 **L3536 止步于 `RadiusTile4Scan`**。
   - 然后 **L3538 `RadiusGridScan<2,true>`**：`RadiusGridScan` 没有形状门（只有 L853 的 UB 断言，恒过）⇒ **它认领**。
6. ⇒ **c3 = `RadiusGridScan<2,true>`，主循环 L961/L1006。** 它不会掉到 L3539 的 `RadiusVecGateScanHalf`（那只是 GridScan 返回 false 的兜底）。

**这是本次唯一"确定"的 ms 格落点**：c3 的判定链上**没有一条依赖未测的 `m` 或 `k`**（前提只有普查已给的 `k≥64`）。

---

## §5 三条要写进台账的规则

1. **c3 落点已定死：`RadiusGridScan<2,true>`（L3538）。** 不要再把 c3 的 µs 归因给 cells / CSR / UbDirect / Tile4 ——
   前三条分别被 `armWorth<0`（L3514）、判题读数、`if constexpr FP16`（L2963）排除，第四条被 `kk>32`（L1295）排除。
2. **c4/c5 的臂只在 `armWorth` 与 cells 的九项门上都过时才是 cells。** `armWorth` 的翻转点：
   c4 `m ≳ 2453–5393`（随 `n` 在 `[16384,24576)` 内移动）、c5 `m ≳ 1459–1511`；c6 恒负。
   ⇒ **任何"c4/c5 在 cells 臂上"的结论，必须先给出 `m` 的实测值**（`m` 至今未测，`AGENTS §0.3`）。
3. **`off = o0 & 63` 是唯一能同时关掉 cells（L2192）与 `UbDirect`（L2965–2966）的位**，
   而它**不在** `RadiusRunRange` 里判，是 `Process` 在 L5886/L5904 分流（`off != 0 ⇒` 相位支 L5918 ⇒ 两段 `RadiusSegs`，
   盒变成 `s0.a0/b0 = (lo0, hi0)`）。⇒ cells 的 L2193 哨兵门（`a0!=0 ∨ a1!=0 ∨ b0<slots ∨ b1<slots`）在 `off!=0` 时**无核可过**
   （相位支里 `a0==0` 只在 `bid==0`、`b0>=e` 只在 `bid==bn-1`，`bn=40` 不可兼得）。
   **本文件不裁定 `off` 的真值**（纯静态不可定），只把它的后果写死：`off!=0` ⇒ c4/c5 也从 cells 掉到 `GridScan`。

---

## §6 复现边界

- 本文每一条行号都是本次**亲自 `read` 该区间**得到的，引用范围：L819–933（GridScan 头）、L960–1019（GridScan 主循环）、
  L1264–1303（Tile4Scan 头）、L1675–1709（`RadiusCellUB`）、L1966–2010 与 L2100–2185（`RadiusCellExactFast`/`RadiusCellGroup`）、
  L2178–2292（`RadiusQueryCells` 头尾 + `RadiusRunSegVecF32`）、L2955–2984（`UbDirect` 门）、L3496–3617（`RadiusRunRange` 全链）。
- **未做、也不该由本文做的**：判题读数（无 NPU、无额度）；`m/k` 的实测反解；`off` 的真值。
- 与既有文档的**不冲突**声明：`build/ARM_LADDER_1204.md` 的 §5.2（`off` 是最可能把三条臂一起关掉的位）与本文 §5 一致；
  `build/armgap/REPORT.md` 的「cells 一套机身」在 §2.4 予以确认并修正措辞。
