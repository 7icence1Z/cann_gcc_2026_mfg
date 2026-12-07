# v2599-c4cellub —— UB 驻留 2D 瓦片 + 1 环 halo 的 cells 臂（c4/c5 fp32 D=2 专用）

- **sid：未发**（本包从未提交判题；`[UNVERIFIED]` 一律指"本机无法实测、只有设计依据"）
- **血统**：`ops/radius/v2571-yub`（`op_kernel/radius.cpp` 366 099 B，md5 `C362617B95B74B3378008A3432FB4F86`）
- **本包 4 文件**（全部 `CRLF=0`，合计 **315 483 B**，上限 395 264 B，余 79 781 B）：

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp`（6820 行） | **286 871** | `6169449BA42769086032603D0B19C597` |
| `op_host/radius.cpp` | 23 620 | `B1388428C26C362B432E9D82A2A81A3F` |
| `op_kernel/radius_tiling.h` | 1 562 | `1036A15004028CF2B3069319C56A7618` |
| `op_kernel/tiling_key_radius.h` | 3 430 | `AFADA4AE46BF3485043760DD0BD40BDE` |

`op_host`／两个 tiling 头与父包**逐字节相同**（本炮只动 kernel 一个文件）。

---

## 1. 唯一变量（具体到行）

| 位置 | 内容 |
|---|---|
| `op_kernel/radius.cpp` **L1720–L2119**（400 行） | 新增臂：`RadiusCubUB`（UB 布局）＋ `RadiusCubDeint` / `RadiusCubRect` / `RadiusCubQVec` / `RadiusCubQEsc` / `RadiusCubRow` ＋ `RadiusCellUB2D<DD,FP16>` |
| `op_kernel/radius.cpp` **L1897** | 熔断开关 `static constexpr bool RadiusCub2DOn = true;`（**本包为开**） |
| `op_kernel/radius.cpp` **L6456** | `KernelRadius::Process` 顶部一行派发：`if (RadiusCub2DOn && RadiusCellUB2D<2, false>(args_)) { return; }` |
| `op_kernel/radius.cpp` **L1911** | 一条退化门：`if (a.m < a.bn) { return false; }`（见 §4c） |

派发是**短路式**的：新臂返回 `false` ⇒ 原地不动的父包路径继续跑；返回 `true` ⇒ 本核本次 `Process` 已全部写完并 `return`。
因此"新臂没接管"这件事**不会**改变任何既有语义（这正是它敢在开关打开的状态下留在包里的原因）。

`RadiusCellUB2D` 的 UB 预算：`static_assert(177 * 1024 <= 184 * 1024, "v2599-c4cellub UB budget exceeded")`（L1753），
14 块平面互不重叠（`xh0/xh1/xhj/t1/t2/gf/raw/p0/p1/rmp/rmf/qc0/qc1` + 尾部 `hi/r32/r64/r64b/msk/dmk`），
常量 `RADIUS_CUB_W=4096`（halo 容量）、`QW=2048`、`NB=2048`（取数块宽）、`MWI=128`（解交错掩码字）、`BIG=3.402823466e38f`。

## 2. 算法

1. **定划分**：每核在点集里取 32 个等距采样点估 2D bbox（`xmn/xmx/ymn/ymx`）。bbox **只用来定瓦片边界**，
   所以采样没看见的边缘点不会漏——边缘瓦片的点窗直接外扩到 `±BIG`。
2. **选格**：在 `a.bn` 的因数里穷举 `gx`，取 `(w0*w1)` 最小者（`w = 边长 + 2r`），`gy = bn/gx` ⇒ **`gx*gy == a.bn`**，40 核正好铺满。
   二维退化（`s0==0` 或 `s1==0`）时退化为 1×bn / bn×1 条带。
3. **点窗**：`[lo0,hi0]×[lo1,hi1] = 本瓦片 ∪ ±r`（边缘方向开成 ±BIG），把窗内点 `x / y / j` 三平面压进 UB（`j` 存**浮点值**，取值 `块起始 + 0..NB-1`）。
   **容量守卫**：`if (nx + bulk + 8 > RADIUS_CUB_W) break;` ⇒ halo 只装前 4096 点，余下的点交给第 6 步的标量兜底，
   并且 `lastJ` 只推进到**真正压入**的最后一个 lane（§4b）。
4. **查询归属盒**：`[ql0,qh0) × [ql1,qh1)`，**闭左开右**，相邻核的边界用**逐位相同**的表达式（`xmn + mx*st0`）算 ⇒
   每个查询恰好一个属主。点窗仍是闭盒，所以属主查询的整个球都在它的 halo 里。**这一条是消除"相邻瓦片双写同一行、谁后写谁赢"竞态的关键。**
5. **精确筛选 + 写回**：矩形测试用 10 条向量 op（`Maxs/Mins/Sub/Mul/Add/CompareScalar`）算出 `dx²+dy² ≤ r²` 掩码 →
   一次 `GatherMask` 压实出候选 `(x,y,j)`（**保持扫描序**，first-K 语义不变）→ 逐查询再 `CompareScalar` 出命中掩码 →
   单次 `GatherMask` 取 j 平面 → `Cast(int32←float)` → `DataCopyPad` 写 `o0` 行（`qid` 前缀＋`-1` 尾）与 `o1` 行（点号＋`-1` 尾）。
   `ignore_same_index` 用 `Adds/Mul/Mins/Adds/Muls(-1e30)/Add` 作用在 `(j-qf)²` 上（同点集才置 -1e30），不加分支。
6. **标量兜底**：`cnt < k`（含 `ignore_same` 剔掉后不够）或 halo 被截断 ⇒ `RadiusCubQEsc(a,u,…,lastJ+1,cnt)` 按扫描序补扫
   `[lastJ+1, n)`。**兜底的起点由 `lastJ`（真正压入的最后一个 lane）决定，不是由"读过多少块"决定**（§4b）。

## 3. 准入 / 回落门表

**接管**（全部满足才进）：`DD==2`、`!FP16`、`!seg`（单批）、`1 ≤ bn ≤ 64`、`1 ≤ m ≤ 32768`、**`m ≥ bn`**、
`32 ≤ k ≤ 256 且 k%8==0`、`256 ≤ n ≤ 262144`、`r > 0 且 r² ≤ BIG`、`0 ≤ bid < bn`、
以及真机上 `o0/o1/x/y` 四个 GM 基址 32 B 对齐（hostsim 里这 4 行在 `#ifndef FPGATE_LAND` 里，否则本地永远进不来）。

**回落**（返回 `false`，走父包原路）：`D=3`、`fp16`、多批（`bx>1` 或 `by>1`）、`k<32` 或 `k` 非 8 的倍数、
`n<256`、`r=0`、`m>32768`、`m<bn`。

按照这套门算术（`build/c4cellub/gate_table.py`，纯算术不编译），**34 用例门禁里有 7 个档位行由新臂接管**：
`csr-c4-d2k64-f32`(b1+b40)、`csr-c4-n24k`(b40)、`csr-c4-m1600`(b40)、`csr-k32-d2-f32`(b40)、
`c4-d2k64-f32`(b1)、`bigpool-d2k64-f32`(b1)。其余 27 行是新臂主动让路（`k=5/8/10/12/16`、`fp16`、`D=3`、`seg`、`r=0`）。

## 4. 三个真 bug 的根因与修法（后人有用的部分）

**(a) 高 j 槽位"消失"——根因是 j 斜坡倍长时加的标量写成了 `0.0f`。**
斜坡用 8 个 `SetValue` + 倍长 `Adds` 生成：`Adds(u.rmp[half], u.rmp, (float)half, half)`。
写成 `0.0f` 后斜坡变成 8/16 周期（实测 `rmp[31]=7, rmp[32]=0, rmp[63]=7, rmp[100]=4`），于是 j 平面整片错，
表现成"高 j 命中丢失/错行"（`xjh_out=7,2,5,2`、`qj=2051,2050`）。修：标量用 `(float)half`。**这一条一修，bn=1 直接 5/5、bn=40 从 0/7 跳到 6/7。**

**(b) 尾块覆盖被虚报**——`lastJ = st + len - 1` 声称最后一个 lane 也被压入了，但 `bulk = len & ~7`，
尾 lane 其实没进 UB，于是标量兜底从 `lastJ+1` 起跳时把它跳过了。
`n=16385` 时最后一块 `len=1, bulk=0` ⇒ 那唯一一个点无人扫 ⇒ `c4ub-n16385` 恰好 10 个 token 全 `(-1,-1)`。
修：**只写 `lastJ = st + bulk - 1`**（今在 L2048）⇒ 兜底从 16385 起跳，7/7 全绿。

**(c) `m < bn` 时行会留在哨兵态**——瓦片按 `a.bn` 铺满，核数多于查询数时"一个查询一行"的属主判定会出现无人认领的最坏情形：
本地 `m=1/7/8/9 @bn=40` 实测 128/768/768/640 个 token 仍是 `424242`（整行没被写），而关掉新臂走父包路径同样四例 `bad=0`。
修：加门 `a.m < a.bn ⇒ 回落`（L1911）。判题 c4/c5 的 `m ≈ 5.1e3–7.6e3 ≫ 40`，不受影响；这条门只是把病态拓扑还给原路径。

## 5. 本地证据（全部 hostsim，**只证语义、不证时间**）

| 门 | 命令 | 结果 |
|---|---|---|
| 34 用例逐字节门禁（**开关 ON**） | `python -B build/v2202_suite/run_suite.py v2599-c4cellub` | **34/34 PASS**，`RESULT: PASS`；其中 7 档行由新臂接管（§3） |
| bn=1 精确档（5 例） | `python -B build/c4cellub/verify_bn1.py` | **5/5 PASS**（`csr=0`） |
| **bn=40 判题拓扑**（7 例，DRVFIX 注入强制新臂） | `python -B build/c4cellub/verify_c4.py` | **7/7 PASS**，逐例 `closed sort32=0 … csr=0` |
| **边界矩阵** bn=1＋bn=40（35 档） | `python -B build/c4cellub/verify_c4_edge.py` | **35/35 PASS** |
| 门算术表（不编译） | `python -B build/c4cellub/gate_table.py` | 34 行 → 接管 7 行 |

边界矩阵覆盖面（`verify_c4_edge.py`）：`n = 16384/16385/20479/20481/24576/24577/262144`（2048 块边界、尾块仅 1 点、
halo 容量截断档）、`m = 1/7/8/9/2048/2049/32768/32769`、`k = 32/40/64/256`、`r = 0.5/6/100/800`（含 `ign+same`）、
以及**必须回落**的 `f16 / D=3 / bx=2 / by=2`。`tailhit=True` 的那两档专门钉 §4b。

`bn=40` 那一档的证据强度说明（AGENTS §9 ⑳）：`verify_c4.py` 的 7 个 c4 形态在 `bn=40` 下逐例都是
**`csr=0`（`csrok=0` 且 `csrno=0`）⇒ 40 个核全部由新臂返回、没有任何一核回落**，即"全部核 ok=1"；
每行都被写过且值逐字节等于 golden ⇒ 不存在漏写/重写。**`Σnq == m` 与逐核 `nq` 计数没有插桩**（本机未做），
这里用"属主盒是解析划分（闭左开右、边界表达式逐位相同）＋ 行级逐字节对拍"作为等价证据；要更硬的读数可后续加计数。

⚠️ `verify_bn1.py` / `verify_c4.py` / `verify_c4_edge.py` 里 `RESULT:` 一栏只看 `Sort32>0`（"一次排序都没跑 ⇒ 排序语义零证据"），
本臂按设计**绕过排序链**（直接按扫描序压实），所以旧两支脚本会打印 `RESULT: FAIL` 而用例全 PASS —— 那是脚本的判据，不是语义失败。

## 6. 契约核对

- **first-K 按扫描序**：候选由 `GatherMask` 按 lane 序压实（j 单调），`cnt>k` 时写回只取前 k 槽；兜底按 `j` 升序追加 ⇒ 与朴素全扫同序。
- **未命中槽位 `(-1,-1)`**：`RadiusCubRow` 先把整行 `Duplicate(-1)` 再填前缀/命中项（`o0` 的 `qid` 前缀也逐槽写 `qid`）。
- **`ignore_same_index`**：`(j-qf)²==0` 时把该项加到 `-1e30`（用 `Muls/Mins` 夹），不改变槽位计数之外的东西。
- **`out` 是 int64**：`Duplicate(int32)` → `Cast(int64←int32)` → `DataCopyPad`（`Duplicate<int64_t>` 真机不支持，AGENTS §0.8 ①）。
- **`workspace_bytes`**：`op_host` 一字未改 ⇒ 仍为 0。
- **扫描全部 `n` 点**：与父包一致（不按 `ptr_x` 收窄点窗）。
- **`r=0`**：被门挡回父包路径（父包已按题面给出整段 `(-1,-1)` 的行为）。
- **禁用项**：包内无 `fprintf/getenv/PRINTF`（已核）；无 `unsigned↔float` 强转（`(float)(int32_t)x` 形式，AGENTS §4 第 7 条）。

## 7. 性能

**`[UNVERIFIED]` —— 本机是 hostsim，不建模时间、不建模 32 B 写粒度，本包没有任何实测时间。**
设计依据（只是方向，不是读数）：把 c4/c5 的"逐查询流式扫描 GM"换成本核 UB 内的**一次压缩 + 逐查询向量压实**，
GM 访问量从 `m × n` 降到 `m`（查询点）＋`n`（点集，每核一份窗内的部分）。
预期收益与反证条件（**预登记，未发炮前不许改**）：c4 `µs ≤ 现行包 × 0.95` 且 c5 退化 `≤ 2%`；任一不成立即回滚。

## 8. 真机风险（本地查不出来，按风险排序）

1. **32 B 写粒度**：`DataCopyPad` 写 `k×8` 字节（`k=64` ⇒ 512 B、`k=40` ⇒ 320 B），基址 `o0 + qid*k` ⇒
   `k` 是 8 的倍数保证 `k*8` 是 32 B 的倍数，但**行基址**是否 32 B 对齐取决于 host 的内存布局 ⇒ 门里加了 `o0/o1 & 31` 检查（真机分支）。
2. **UB 177 KB**：`static_assert` 只在本机编译期过；真机 UB 184 KB 的可用量若小于 177 KB 会直接编译/运行失败。
3. **`Adds<int32_t>`**：本包用到的 int32 向量 `Adds` 在真机有先例（`v719` 8/8）⇒ 视为可用；`Duplicate<int64_t>` 明确不用。
4. **`SyncAll`/跨核同步**：新臂**没有**任何跨核同步（每个核只写自己属主的行）⇒ 不触 AGENTS §4 第 3 条。
5. 排序链：新臂绕开排序，真机上"排序臂没跑"这件事本身对判题无影响（first-K 不靠排序），但本地的
   `Sort32>0` 覆盖读数会随之下降 —— 34 用例里仍有 11 个走排序链的用例（继承自父包）。

## 9. 复现 / 工具

| 用途 | 命令 |
|---|---|
| 重新插入新臂（幂等，唯一真源是 `build/c4cellub/snippet_ub2d.hpp`） | `python -B build/c4cellub/reinsert.py` |
| 34 用例门禁 | `python -B build/v2202_suite/run_suite.py v2599-c4cellub` |
| bn=1 / bn=40 / 边界矩阵 | `python -B build/c4cellub/verify_bn1.py` / `verify_c4.py` / `verify_c4_edge.py` |
| 单例深挖（打印行内容、可开关注入） | `python -B build/c4cellub/probe_one.py <case> <bn> <inject 0/1>` |
| 门算术表 | `python -B build/c4cellub/gate_table.py` |

`verify_c4*.py` 里的"注入"= 往 `run_suite.DRVFIX` 追加一条驱动补丁（`run_suite` 的 `bn=40` 档只喂
`RadiusGlobalCSR`，新臂默认到不了那里），**不改任何冻结文件**；脚本用完即 `pop`。
