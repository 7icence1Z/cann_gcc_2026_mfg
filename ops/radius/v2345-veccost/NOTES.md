# v2345-veccost —— 向量 op「发射-退役」单价标定探针（入口每核一次 · K 由 host 按 shape 派）

> 体裁：**标定探针**（不是提速包）。它唯一要回答的问题是：
> **在一条串行依赖序列里，一条 256-lane 向量指令的「发射-退役」价是多少 cycle？**
> 候选答案互相矛盾：**10 cycle/op** vs **200 cycle/op**（20×）。这一格不定下来，
> 「µs 四格机身 ≈ 3800 cycle/核、其中 ≈30 条向量 op 是否占主导」就无法判断，后续所有排期都建在沙上。

---

## 0. 一句话

在 `radius()` 全局入口**每核恰好执行一次**的位置，按 `tiling->probeMode = K` 注入 **K 组
〈一条 256-lane `Adds` + 一道 `PipeBarrier<PIPE_V>`〉**；host 按 shape 把四格派成 K = 32 / 128 / 512 / 2048
（跨 64×），**ms 四格一律 K = 0**。用四个 Δµs 做最小二乘，先得「组价 = op + 屏障」，
再减掉已知屏障价 1.04 cycle，即得 **op（cycle）**。

---

## 1. 血统与 md5

血统包：`ops/radius/v2335-us4-fma`（整目录复制，**未改动任何既有包**）。

| 文件 | v2335 字节 / md5 | v2345 字节 / md5 |
|---|---|---|
| `op_kernel/radius.cpp` | 340 492 / `6c4387b2b496c7750af718932ce9b9d9` | **343 495** / `12296195a9f79e994ed51507b771cabf` |
| `op_host/radius.cpp` | 22 801 / `3a9117f4cbec71b55c9dc38203abcd38` | **23 928** / `a3e8832e52ccad711e99fb1cf2bd7d9a` |
| `op_kernel/radius_tiling.h` | 1 562 / `1036a15004028cf2b3069319c56a7618` | **2 002** / `d0aa5fa945faa186f746d5ebfcb36c0c` |
| `op_kernel/tiling_key_radius.h` | 3 430 / `afada4ae46bf3485043760dd0bd40bde` | 3 430 / `afada4ae46bf3485043760dd0bd40bde`（**未改**） |

编码体检（kernel / host / header 三份）：`\r\n` 计数 **0**、无 BOM、无 U+FFFD、无 0x00–0x1F 控制字符。

---

## 2. 唯一变量（具体到文件与行）

**变量 = 「`RadiusTilingData` 末尾追加一格 `probeMode`，host 按 shape 派 K，kernel 在入口每核一次消费」**。
四份改动互为一体、无法拆分（拆掉任何一份，K 都到不了 kernel；见 §2.4）。

### 2.1 `op_kernel/radius_tiling.h` — L28–L33（追加在 `};` 之前）

```cpp
    uint32_t probeMode;      // 改前不存在
```
**只追加不重排** ⇒ 前 12 格的偏移与 v2335 逐字节一致（ABI 前缀不变）。

### 2.2 `op_host/radius.cpp` — L178–L195（插在 `tiling->qblk = qblk;` 之后）

```cpp
uint32_t probeK = 0u;
if (!wide_axis) {
    if (d == 3) {
        probeK = (dtype_x == ge::DT_FLOAT16) ? 128u : 32u;
    } else if (d == 2) {
        probeK = (dtype_x == ge::DT_FLOAT16) ? 2048u : 512u;
    }
}
tiling->probeMode = probeK;
```
判据**只用 shape 量**（`wide_axis` / `d` / `dtype_x`），不看用例号、不看批次签名（AGENTS §5.7）。

### 2.3 `op_kernel/radius.cpp` — 5 处（**全部落在 `[CORE-END]` 之后**，即改写入口段）

| 行 | 改前 → 改后 |
|---|---|
| L5896 | `static_assert(sizeof(RadiusTilingData) == 48u, "v1923: ...")` → `== 52u, "v2345: 13 x 4 B（probeMode 追加在末尾）"` |
| L5909 | （新增）`static_assert(__builtin_offsetof(RadiusTilingData, probeMode) == 48u, "v2345: probeMode 槽位漂移");` |
| L5920 | （新增）`uint32_t tvProbe;` — 第 13 格 tiling 标量 |
| L5955 | （新增）`tvProbe = tilUb.GetValue(12u);`（在 `tvQblk = tilUb.GetValue(11u);` 之后；`DataCopyPad` 的 `blockLen = sizeof` 已随结构体变 52 B ⇒ 第 13 格已在 UB 里） |
| L5958–L5987 | （新增）**探针块**，见下 |
| L6131 | （新增）`tiling_data.probeMode = tvProbe;`（只为结构体自洽，无消费点） |

探针块正文（L5969–L5987 核心部分）：

```cpp
    if constexpr (SMALL_US) {
        const uint32_t vcK = tvProbe;
        if (vcK > 0u) {
            LocalTensor<float> vcBuf(TPosition::VECCALC, 1024u, 256u);
            Duplicate(vcBuf, 0.0f, 256u);
            PipeBarrier<PIPE_V>();
            for (uint32_t vcI = 0u; vcI < vcK; ++vcI) {
                Adds(vcBuf, vcBuf, 1.0f, 256u);
                PipeBarrier<PIPE_V>();
            }
            SetFlag<HardEvent::V_S>(0);
            WaitFlag<HardEvent::V_S>(0);
            const float vcV = vcBuf.GetValue(0u);
            if (vcV == -987654321.0f) { reinterpret_cast<__gm__ int64_t *>(out)[0] = -777777LL; }
        }
    }
```

### 2.4 为什么这四份不能拆

| 单拆 | 后果 |
|---|---|
| 只改 kernel（K 硬编码） | 一个包只能测一个 K，四点不能一发同取 ⇒ 斜率与截距无解 |
| 只改 tiling.h + host（kernel 不读） | K 到不了 kernel，等于没注入（预登记的「四格 Δ 全 0」= 仪器失效） |
| 只改 kernel 不读 tiling | 同上 |

---

## 3. 为什么放在「入口 · 每核一次」

1. **必须是 µs 四格真的会走的位置。** µs 四格走 `SMALL_US == 1` 的薄路 `RadiusSmallDirect` 并**提前
   `return`**，根本进不了 `Process()`。任何挂在 `Process()` / 内层循环里的注入，对 c1/c7/c2/c8
   都是**从不执行**（= 预登记的失效形态）。唯一安全的公共点是 `radius()` 入口、读完 tiling 之后、两个分支之前。
2. **必须在 `#ifdef RADIUS_HAVE_VEC` 之内**：向量 op 只在向量机身里才有意义。
3. **双层闸（`if constexpr (SMALL_US)` + `if (vcK > 0u)`）**：
   - 编译期闸把整段从 `SMALL_US == 0` 的实例里**整块丢弃** ⇒ ms 四格（c3–c6）连死码都不留；
   - 运行期闸保证 K = 0 时一条指令都不执行。
   两道闸各自独立、互为冗余（下面的入口段实测逐条验了）。
4. **每核一次**：`radius()` 每核只进一次（判题拓扑 µs 四格 `blockDim = 20`，于是正好 20 份）；
   于是 **Δ 总量 = 20 × K 组**，与「每条查询 / 每个点块」的分布无关 —— 这正是「单价标定」要的形状。
5. **保活**（照 `v2342-shape-ruler-n` 的惯用法）：`vcBuf` 先清零、每轮 `+1.0f`，读回恰为 `(float)K`
   （K ≤ 2048 ⇒ fp32 精确），再与 `-987654321.0f` 比较 —— **算术上恒假**，真分支只写 `out[0]`。
   ⇒ `Adds` 不可能被优化掉（结果被 `GetValue` 消费），也**不可能改动 golden**。
6. **UB 预算 0 增加**：内核 UB 是**手写绝对字节偏移**（无池分配器），`vcBuf` 落在字节 1024
   （紧接 tiling 临时视图的 `[0,64)`）、256 float = 1024 B（32 B 对齐），后续两条路都会重写该区。
   ⇒ 不需要向 `GetWorkspaceSizes` 要一个字节（`workspace = 0` 红线不受影响）。
7. **`PipeBarrier<PIPE_V>` 与 `Adds` 同址累加**：制造一条真实的 V 依赖链，让「发射-退役」价不能被
   流水掩盖；屏障把 V 队列排空 ⇒ 串行测得的正是**一条 op 的完整往返**。

### 3.1 已知的口径缺口（必须随读数一起报）

- 循环控制（比较 + 跳转）**没有**用 `#pragma unroll 1` 压掉（全仓 kernel 里 `#pragma` 命中数 = 0，
  不引入新体例）。K 是运行期值 ⇒ 不可能整段展开；但每轮仍有几条标量指令。
  这些指令走的是标量流水，与 `PipeBarrier<PIPE_V>` 后的 V 队列**并行**，因此预期大部分被掩盖；
  真占多少算在「组价」里，**报 `op` 时按 `op = 组价 − 1.04` 给，并把这条缺口写进误差项**。
  量级：H1（10 cycle/op）下它可能占 10~20%；H2（200 cycle/op）下可忽略。
- 本探针测的是**依赖链**价（每 op 排空），不是**吞吐**价（连续无依赖发射）。两者本就能差一个量级，
  而「µs 四格机身里那 30 条 op 是串行还是可流水」正是这次要裁决的事 —— 所以测串行价是**有意的口径选择**。

---

## 4. `probeMode == 0` 与 v2335 逐位相同：论证

**（a）三道门唯一编译的那段，字节相同。** 三脚本都只取 `[CORE-BEGIN]..[CORE-END]`
（`tools/radius_hostsim.py::extract_core`）。本源文件的 CORE 段长度 293 372 字符、
md5 `942cd08ef365b8976fc0e789b303e024`，与 v2335 **完全一致**；5 处改动全部在 `[CORE-END]`（L5671）之后。

**（b）K = 0 时注入段一条指令都不执行**（实测，非推断）：入口段编译+执行校验
（`build/veccost_kentry_check.py`，见 §5.4）在 µs 实例上 K = 0 与 K = 32/128/512/2048 的
计数器差恰为 `K+1`；把 K = 0 再跑一遍，Δvec/Δbar/Δsf/Δwait 全为 **0**。

**（c）ms 四格（c3–c6）连死码都不留**：`if constexpr (SMALL_US)` 为假 ⇒ 整段不实例化；
实测同一个 ms 实例在 K = 0 与 K = 32 下 `vec=330 / bar=110` **逐位相同**（§5.4 末两行）。
host 侧对 `wide_axis == 1` 也恒派 0（`if (!wide_axis)`）。

**（d）`probeMode == 0` 时与基线相比真正留下的差异只有两条，都不碰 golden**：

| 差异 | 量 | 为什么不影响结果 |
|---|---|---|
| `sizeof(RadiusTilingData)` 48 → 52 | `DataCopyPad` 多搬 4 B（第 13 格） | host 侧同一份结构体也 +4 B，tiling 注册/长度全由 `sizeof` 驱动；落点仍是同一个 64 B UB 视图 `[0,64)`，不越界 |
| `tiling_data.probeMode = tvProbe` | 每核一次 4 B 寄存器→UB 存 | 该字段在内核里除 §3 的探针外无任何读点；不写 GM |

**（e）输出等价已实测**：K = 0 / 32 / 128 / 512 / 2048 五次运行的 `out` 缓冲**逐字节相同**
（本机 CPU 语义模拟，`memcmp`），ms 实例同样。

⚠️ 诚实边界（不许拿本地绿当真机绿，AGENTS §4.6）：本地 shim **不建模 32 B 写粒度**，也**不建模
「AICore 禁 unsigned↔浮点强转」**。本包新增代码里**没有**任何浮点↔整型强转
（`0.0f` / `1.0f` 是字面量，`(float)K` 只出现在注释里），写粒度只涉及一个 32 B 对齐、1024 B 长的
`Duplicate`/`Adds` 区间 ⇒ 两类已知盲点都未触及。

---

## 5. 门禁读数（本机，`$env:PYTHONUTF8='1'`；全部当场跑，无转抄）

### 5.1 ① `build\v2202_suite\run_suite.py v2345-veccost` —— **34/34 PASS**（RESULT: PASS）

排序链覆盖：`Sort32 > 0` 11 个用例 / `MrgSort > 0` 11 个 / `RadiusSortPoolG > 0` 11 个；
最强一发 `csr-c3-d2k64-f16`（Sort32 348 次 / 185 920 proposal）。
其中含 **`b40` 拓扑**两例：`c7-d3k8-f16 b40 PASS`、`c2-d2k8-f32-bx2by2 b20 PASS`。

### 5.2 ② `build\v2325_us_tu.py v2345-veccost` —— **34/34 PASS**

末行 `RESULT: FAIL（一次 Sort32 都没跑 ⇒ 排序语义零证据）` 是**该脚本对 µs key 的预期行为**
（排序链不在 µs tiling key 的实例里），与 v2343 同形；判据看的是 `34/34` 与逐例 `PASS`。

### 5.3 ③ `build\v1032_pc.py v2345-veccost` —— **不可用，且与本次改动无关**

编译失败，错因是 `Sort32` / `MrgSortSrcList` / `MrgSort` 未声明
（`build/research/2dtile/_suite_pc/_tu_v2345-veccost_B.cpp`）。
**决定性对照：拿同一个脚本去编血统基线 `v2335-us4-fma`，报错逐字相同**
（`_tu_v2335-us4-fma_B.cpp`，`MrgSortSrcList was not declared` 等）⇒
该脚本的 TU 只拼了 `shim2dt.h`、没拼 `build/v2202_suite/shim_sort.h`，
而排序链是在 v2335 之前就进了 CORE 段的 ⇒ **这门对本血统的包一律编不过，对本包零信息量**。
（不修它：`build/` 既有脚本是冻结区，AGENTS 交付纪律。）

替代证据（bn≠1 拓扑）：§5.4 的 ②（`bn=20` 逐核）＋ §5.1 的 `b40/b20` 两例。

### 5.4 ④ **入口段**编译 + 执行校验：`build\veccost_kentry_check.py v2345-veccost` —— **RESULT: PASS**

为什么需要它：三道门都只编 CORE 段（§4a）⇒ 本包 5 处改动**落在三道门的视野之外**，
「K 真能到 kernel 吗 / 注入真跑了吗」三道门一概回答不了。本脚本把
`PRELUDE+HELPER+HALF_REF + shim2dt.h + shim_sort.h + radius_tiling.h + CORE 段 + CORE-END 之后的入口段`
拼成一个 TU，`g++ -O1` 编过之后**直接调 `radius()` 全局入口**（真机同一条路径）并读 shim 计数器。

```
[us ] K=    0  vec=330 bar=110 sf=6 wait=6   (基线)
[us ] K=   32  vec=363 (exp 363)  bar=143 (exp 143)  sf=7 (exp 7)  wait=7  out==K0:1
[us ] K=  128  vec=459 (exp 459)  bar=239 (exp 239)  sf=7 (exp 7)  wait=7  out==K0:1
[us ] K=  512  vec=843 (exp 843)  bar=623 (exp 623)  sf=7 (exp 7)  wait=7  out==K0:1
[us ] K= 2048  vec=2379 (exp 2379)  bar=2159 (exp 2159)  sf=7 (exp 7)  wait=7  out==K0:1
[us bn=20] K=0 ⇒ vec=664 bar=480 ; K=32 批次再多 660/660 (exp 660/660) ; out 全同:1
[ms ] K=    0  vec=330 bar=110
[ms ] K=   32  vec=330 bar=110   (与 K=0 逐位相同：probe 被 if constexpr 丢弃)
RESULT: PASS
```

读法（逐条对应预登记的判据）：
- **K 组真的跑满**：Δvec = Δbar = **K + 1**（1 条 `Duplicate` + K 条 `Adds`；1 道初值屏障 + K 道屏障），
  五格全中，**没有一条被优化掉**；
- **保活只花 1 次 V→S**：Δsf = Δwait = **1**；
- **golden 不变**：五次运行 `out` 与 K = 0 **逐字节相同**；
- **每核一次**：`bn=20` 跑 20 个核（bid 0..19）⇒ K = 32 批次比 K = 0 批次恰多 **660 = 20 × 33**（向量与屏障都中），
  20 份 `out` 全同 ⇒ 「K 组 × 核数」这个线性关系成立，判题机 `blockDim = 20` 下总量就是 20K；
- **ms 四格零注入**：ms 实例 K = 0 与 K = 32 计数逐位相同。

⚠️ 本机 shim **只证语义与接线，不出性能**（AGENTS「本地绿 ≠ 真机」）。它证明的是
「K 从 host 那一格出发、经 tiling 第 13 格、到 kernel 变成 K 组真 op」这条链**通**。

### 5.5 `bn=40` 逐核查询数

本包**不改**任何与「每核工作量 / `cap` / 分区」有关的分支（唯一改动是入口探针与 tiling 第 13 格），
且 `bn=40` 拓扑只出现在 ms 四格 ⇒ 那里 `K = 0`、探针被编译期丢弃。
因此 `Σnq == m` / 每核 `ok=1` 的判据由 `v2335-us4-fma` 的既有读数继承，本包不新增证据；
新的 bn≠1 证据只有 §5.4 的 `bn=20` 逐核一项。

---

## 6. K 派发表与两假说的预期读数

| 格 | 判据（`wide_axis == 0`） | K | 组数 × 每核 = 总量（20 核） |
|---|---|---|---|
| c1 | `D=3 ∧ !fp16` | **32** | 640 组 |
| c7 | `D=3 ∧ fp16` | **128** | 2 560 组 |
| c2 | `D=2 ∧ !fp16` | **512** | 10 240 组 |
| c8 | `D=2 ∧ fp16` | **2048** | 40 960 组 |
| c3–c6 | `wide_axis == 1` | **0** | 0（一个字节都不许变） |

预期 Δ（µs，按 AIV ≈ 1 800 cycle/µs 折算；每格重复性 c1 ±0.05 / c2 ±0.18 / c7 ±0.15 / c8 ±0.05）：

| 假说 | 组价 | c1 (K=32) | c7 (K=128) | c2 (K=512) | c8 (K=2048) |
|---|---|---|---|---|---|
| **H1** op ≈ 10 cycle | 11.04 | **+0.20** | **+0.78** | **+3.1** | **+12.5** |
| **H2** op ≈ 200 cycle | 201.04 | **+3.6** | **+14.3** | **+57** | **+229** |
| 差异 | 18× | 18× | 18× | 18× | 18× |

反解口径（写死在 NOTES 里，避免事后挑口径）：
`组价 = Δµs × 1800 / K`（每核一次、20 核），先做**过原点**最小二乘（Δ 对 K），
再做**带截距**最小二乘；两条都报，然后 `op = 组价 − 1.04`（`PipeBarrier<PIPE_V>` 已知 ≈1.04 cycle）。
四点自洽性检验：若过原点与带截距两条斜率相差 > 2×，说明接线有问题而不是物理量。

---

## 7. 预登记判据与反证条件

**主判据（任一成立即结束这一炮）**
1. 四格 Δ 与 K 的线性关系成立（R² ≥ 0.98，过原点与带截距两条斜率同号同量级）⇒ 读出 `op`。
2. `op` 落在 [5, 20] ⇒ 支持 H1；落在 [150, 260] ⇒ 支持 H2；落在 (20, 150) ⇒ **两个候选都不对**，
   如实报「第三个数」，并说明它对应的是「发射价」还是「退役价」。

**反证条件（预登记，出现即判本炮作废，不许事后解释）**
1. **四格 Δ 全 ≈ 0**（|Δ| < 0.1 µs 且四格无梯度）⇒ **仪器失效**（tiling 没送到 / 分支没跑），
   **不是「向量 op 免费」**。立即停，不许把它写成物理结论。
2. 任一 ms 格（c3/c4/c5/c6）的 µs 变化超过该格噪声 ⇒ `wide_axis == 1` 分支有 bug ⇒ 整包作废。
3. 任一格 Runtime Error / Compile Error ⇒ 整包作废（首要怀疑：UB 偏移 1024 与 µs 薄路已用区冲突）。
4. c1 与 c7 反解出的 `op` 相差 > 3× ⇒ 分派/接线错（同一条指令，只差 K），先修仪器再读数。
5. **c2 是窗口计**（同码可漂 +18%）⇒ 只允许用 c1/c7/c8 的三点定斜率，c2 只作自洽性校验。

---

## 8. 发炮步骤（led 执行；本文件不发起）

1. 三道门已过（§5.1/5.2；§5.3 对本血统不适用，已在 §5.3 说明）；
2. 上传 4 个文件（`radius_tiling.h` / `tiling_key_radius.h` / `op_host/radius.cpp` / `op_kernel/radius.cpp`），
   `workspace_bytes` 仍为 0；
3. **一发即够**：四个 K 同时列出 ⇒ 一次提交同时给出斜率与四点自洽性；
4. 读数到手后按 §6 口径反解，按 §7 判 H1 / H2 / 第三个数。

**sid：未发。**

---

## 9. 风险清单（按「会不会让整炮作废」排序）

| # | 风险 | 触发条件 | 兜底 |
|---|---|---|---|
| 1 | **仪器失效**：K 进了 tiling 但探针没跑 | 四格 Δ 全 0 | 反证条件 1；本地 §5.4 已证链路通，故首要怀疑「入口被绕开」（若判题机 kernel 入口与我读到的不是同一处） |
| 2 | UB 偏移 1024 与 µs 薄路冲突 | c1/c7/c2/c8 任一 RE 或 WA | 本地 `out` 逐字节相同；真机若炸，把 `vcBuf` 挪到 2048 或改用 `tilUb` 之后的尾部空档重发 |
| 3 | 保活被优化掉 | Δvec < K | 结果被 `GetValue` 消费并进 `if` ⇒ 不可能；若真出现，按反证 1 处理 |
| 4 | 循环控制污染单价 | 见 §3.1 | 报 `op` 时单列误差项；H1 档下偏大、H2 档下可忽略 |
| 5 | 探针把 c8 拖到 50× 慢 | K = 2048 | 这是标定炮的**设计意图**，不计对错；但**不许**把它当「性能包」报 |
| 6 | 判题机窗口漂移 | c2 单独动 | 见反证 5，只用 c1/c7/c8 定斜率 |

---

## 10. 一句话交付

**H1 与 H2 相差 18×，而 c1 的预期 Δ 已分别是 0.20 vs 3.6 µs（c1 重复性 ±0.05 µs）⇒
单发就能读出「是哪一档」；四个 K 同发还能顺带给出四点自洽性。**
本包不改任何既有包、不改 `tools/`/`docs/`/`refs/`/`data/`/`build/` 既有脚本，不含 git 写操作。

---

# 🔴 判决（2026-12-03 21:5x，lead 写）：**本包不发 —— K 走的 offset 48 已被实测证死**

本包把注入组数 `K` 放在 `radius_tiling.h` 的**第 13 格 `probeMode`（offset 48）**，host 写、kernel 用
`tilUb.GetValue(12u)` 读。**这一格不会被搬到 kernel，读到的恒为 0 ⇒ 一发下去四格全无变化。**

证据是同一血统的两发判题机实测（只差 host 一个字符）：

| 发 | host `kProbeMode` | sid | 结果 | `precision_ratio` |
|---|---|---|---|---|
| `v2343-precision-probe` | `0u` | `6b116d2d85ad43bbe0e1ee4a` | 8/8 Pass | 全 1 |
| `v2343b-precision-probe-m1` | **`1u`** | `6b11730d85ad43bbe0f982e7` | 8/8 Pass | 全 1 |

`probeMode == 1` 的代码是**故意破坏输出**的（行 1 全槽写 `1e6`、行 0 空槽写 `qi`）⇒ **跑了必然 WA**。
它没 WA ⇒ 那段一次没执行 ⇒ `td.probeMode` 恒 0。**完整论证与机制见 [`build/TILING_ABI_1203.md`](../../build/TILING_ABI_1203.md)。**

## 判决附带：靶子也换了（不是换个字段重发）

`v2335` 的 c1 机身实测 **3 890 cycle/核**，而 `us4body` 自数向量 op 约 **30 条/核**：
op = 200 cycle ⇒ 30×200 = 6 000 > 3 890（不可能）；op = 10 cycle ⇒ 300 cycle = 机身的 8%（不是杠杆）。
⇒ **"向量 op 单价"这笔账已经被实测机身算术否掉一半，不值得再花一发。**

改测 `AGENTS §0.1` 第三条那个从没被直接测过单价的量：**一次真 V→S 往返**。
见 `ops/radius/v2346-vsprice/`（`constexpr VC_K = 256`，不碰 tiling 结构体）。

## 本包仍然有效的交付物

**`build/veccost_kentry_check.py`** —— 用 g++ 编"入口段 + shim"、直接调 `radius()` 全局入口、读 shim 计数器。
它证明了：**`Δvec = Δbar = K+1` 精确命中（一条都没被优化掉）、`V→S` 只 1 次、五次运行 `out` 逐字节相同、
`bn=20` 时 `20×33=660` 精确、ms 实例零注入。** 这条仪器补了「三门只编 CORE 段、对入口段零覆盖」的盲区，
应改造成 `build/vsprice_kentry_check.py` 继续用。

**⚠️ 它的盲点必须记住**：本地没有平台那一步，**它证明不了 tiling 字段会被搬运**。本包正是死在这一步上。
