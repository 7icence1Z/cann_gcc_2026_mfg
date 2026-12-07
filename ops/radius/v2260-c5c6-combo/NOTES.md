# v2260-c5c6-combo —— c5（D=3 `wcap=2560` + `postS`）× c6（X 分位四分桶 + 入口门放宽）合包

> **状态：🟡 待判题**（本地 34/34 + 2 个 p8 大 shape + `bn=40` c6 40/40 触发全绿；**未发平台，sid = 未发**）
> **四文件合计 389 709 B（红线 390 000，余 291 B）**，`CRLF = 0`

## 0. 血统（两个已审计包的原样合并，不改任何一边的逻辑）

| 来源 | 内容 | 文件 md5 |
|---|---|---|
| `ops/radius/v2258-c5-combo/`（lead 已审） | D=3 的 `wcap = 2560`（`wcap` 与池宽 `pcap` 解耦）、c5 的 `postS`（`qn ≤ 8` 不排整池）—— 全在 `RadiusGlobalCSR` 一侧 | 基座 `op_kernel/radius.cpp` 343 068 B |
| `ops/radius/v2254-c6-bal4/`（lead 已审） | `RadiusC6XWin`（c6 臂：64 点 UB 自采样 + 3 分位四分桶 + 连续窗口扫描、零 `SyncAll` / 零 GM scratch）+ 调用点搬出 `USE_CSR` | 臂块 16 946 B，`op_kernel` 357 434 B |
| **本包** | `op_kernel/radius.cpp` **361 916 B / 6465 行** md5 `75633dd5be37861b16da9dff2b364b6b`；`op_host/radius.cpp` 22 801 B md5 `3a9117f4cbec71b55c9dc38203abcd38`；`tiling_key_radius.h` 3 430 B md5 `afada4ae46bf3485043760dd0bd40bde`；`radius_tiling.h` 1 562 B | — |

**为什么可以合、且不违反"一个变体只改一件事"**：两条改动落在**互斥的区域与互斥的格子**——
① `wcap/postS` 在 `RadiusGlobalCSR` / `RadiusSortPoolG` 一侧，只被 **ms 档（c3/c4/c5）** 走到；
② c6 臂是独立的 `noinline` 函数（自带局部 UB 声明与 `static_assert`），**只被 c6 档进入**，且它的入口门
`d==2 ∧ !fp16 ∧ k≤32 ∧ n≤8192 ∧ !seg` 与 c3(D=3)/c4(n≥16384)/c5(k≥64) **结构性互斥**。
⇒ 两者在真机上**不会同时执行**，合包不产生交互项；分开发只会白烧一发额度（T84 窗口内一发双杀）。

## 1. 本包对 v2258 的两处机械搬运（唯一改动）

1. **ARM 块整体搬入**：从 v2254 的 `// ============ [v2228 · 唯一变量] c6 专属…` 到 `// ============ [v2023]`
   （16 946 B，328 行）原样插到 v2258 同名分节标记之前 —— `noinline` 函数体自带 UB 布局，与 v2258 的臂零干扰。
2. **HOOK**：`Process()` 里、`if constexpr (!SMALL_US && USE_CSR) {` **之前**插入
   `if constexpr (!SMALL_US) { constexpr bool kIsFp16b = sizeof(DT_X)==2; if (!kIsFp16b && off==0 && td_.d==2u) { RadiusC6XWin<2,false>(args_, DevSyncAll{}); } }`
   ⇒ c6 不再依赖 host 的 `csr_shaped` 实例化（T83 就死在这里：`USE_CSR` 与臂的门是两套谓词）。
   只在 `v2260` L6127–6133（`kIsFp16b` 在 L6130、调用在 L6132）。
3. **体积**：四文件 389 709 B > 390 000 时**只删注释**——本次删掉 4 行 `[v2254]` 纯注释（−281 B），
   **逻辑代码一行未动**（`bool RadiusC6XWin` 里 `WholeReduceMax` ×2、`if (qa >= qb)`、`a.ignSame` 跳过等处全部保留）。

## 2. 门禁读数（本机无 NPU ⇒ 只证语义与触发，时间一律 `[UNVERIFIED]`）

| 门 | 命令 | 结果 |
|---|---|---|
| 常设 34 用例 | `python -B build\v2202_suite\run_suite.py v2260-c5c6-combo` | **34/34 PASS**，`RESULT: PASS` |
| p8-c4 大 shape | `python -B build\v2230_s4\probe8.py v2260-c5c6-combo` | `p8-c4-n24k-m25600  b40 PASS` `sort32=1157 mrg=3699 calib=40` `csr=40` |
| p8-c5 fp16 大 shape | 同上 | `p8-c5-n57k-m5120-f16  b40 PASS` `sort32=207 mrg=1429 calib=40` `spOK=1650` `csr=40` |
| **c6 判题拓扑 `bn=40`** | `python -B build\v2260_merge\chk40.py` | `c6-k12-n8192-ru6 b40 PASS`，**`C6DBG call=40 true=40`**（40/40 核真进臂） |
| 四桶分布（同用例） | v2254 已测，本包臂块逐字节同源 | `of=[0,2120,4064,6280,8208]` ⇒ 桶 `[2120,1944,2216,1928]`，最大桶 **27.0%**（v2236 为 55.4%） |

- `p8-c4/c5` 两行的 `csr=40` 证明 **ms 档仍 40/40 核走 `RadiusGlobalCSR`**（v2258 的 `wcap=2560`/`postS` 路径），
  与 c6 臂互不吞并。
- 两个 p8 用例都是 `bn=40` 的真实大 shape（`n=24576/m=25600` 与 `n=57344/m=5120`），即 AGENTS §0 第 ⑳ 条要求的判题拓扑。

## 3. 红线自检

| 红线 | 实测 |
|---|---|
| 四文件 < 390 000 B | **389 709**（余 291） |
| `CRLF = 0` | **0**（三文件均 `\r\n=0`，生成器断言） |
| 包内 `printf/fprintf/getenv/PRINTF/C6DBG/TEST-ONLY/OFDBG` | **全 0** |
| 臂内 `SyncAll` 调用 | **0**（全文 11 处全是注释/`DevSyncAll` functor 定义；臂内只 `(void)sync;`） |
| `unsigned ↔ float` 强转 | **0**（新增代码零处） |
| `workspace[0] = 0` / host / tiling_key 未动 | ✓（md5 与 v2258/v2254 同源包逐字节一致） |
| 既有 5 个 `noinline` 未改 | ✓ |

## 4. 预期与预登记判据 `[UNVERIFIED]`

- **c5**：v2258 的预登记增益（D=3 `wcap` + `postS`）不变；本包对 c5 的唯一影响是**多一段永不进入的死代码**
  （~17 KB，`noinline` 不进热路径；AGENTS §0.5 第 2 条：静态体积对启动**零影响**）⇒ c5 读数应与 v2258 逐格同（±0.5 µs）。
- **c6**：T83 从未进入臂（183.070 µs = 旧路）⇒ 本包是**臂第一次真跑**，模型 2.4~3.0× ⇒ **60~75 µs**；
  分位桶再把块扫描 2.43→1.53（−37%）。
- **判据**：
  - **A（必须）** 8/8 Pass，且 c5 **不慢于** v2258 的同窗读数（±0.5 µs 内），c6 **< 170 µs**（否则臂仍未进 ⇒ 还有门不匹配）。
  - **B** c6 ≤ 120 µs ⇒ 兑现一半以上；**C** c6 ∈ [60,90] µs ⇒ 收作 c6 专线基线。
  - **D（反证）** 若 c6 ≥ 183 µs 且 c5 无变化 ⇒ 臂没进，立刻查 `k∈[33,63]` / `n>8192` / `a.probe` / `m<8·bn` 四条残余门。
  - **E** 若 c5 比 v2258 慢 >1% ⇒ 先怀疑 `p8` 那两格里 `wcap` 与 c6 臂的 UB 布局互相惩罚（本机测不出，只能逐格比 µs）。

## 5. 覆盖黑洞（与本包同源，未新增）

`k ∈ [33,63]`、`n > 8192`、`a.probe != 0`、`m < 8·bn`、`a.seg`/`bx>1`/`by>1`、`d != 2` ⇒ c6 一律**静默回落**旧路（正确性安全，收益为 0）。
`y == x ∧ ignSame` 只在 `bn=1` 覆盖（v2254 的 `same-ign` 三例），`bn=40` 只跑了 `y != x`。

## 6. 复现

```
python -B build\v2260_merge\make.py                    # 从 v2258 + v2254 重放合并，打印尺寸/md5/CRLF
python -B build\v2202_suite\run_suite.py v2260-c5c6-combo
python -B build\v2230_s4\probe8.py v2260-c5c6-combo     # p8-c4 / p8-c5 大 shape（bn=40）
python -B build\v2260_merge\chk40.py                    # c6 bn=40 触发 + 正确性
```

## 7. 下一发评估：`v2262-c6-bal5`（5 桶 = 4 切点，目标 1.0 块/查询）

- **为什么还有钱**：`n8 = 8208` ⇒ 4 桶理想 2052 **> 2048（= 一个扫描块）** ⇒ 结构上必有一桶 2 块，平均 1.53 块/查询。
  5 桶 ⇒ 每桶 ≈1642 ⇒ **1.0 块/查询（−35% 块扫描）**。
- **UB 账**：只需要 `of[0..5]`（int32 ×6 = 24 B，现 `of[5]` 已存在 ⇒ **零新增 UB**）；
  第 4 个切点复用现有 `smp / scrI / neg / rdc` scratch（已在死区 `raw`）⇒ **零新增 GM、零新增 `SyncAll`**。
- **代价**：多一次「6 步二分求 q20/q40/q60/q80 之外的那一个切点」（≈+0.1~0.27 µs/核，一次性）；
  池构建从 3 区域压实变 4 区域（多一趟 `GatherMask`，一次性 ≈+0.1~0.3 µs）；代码 ~+400 B。
- **收益 `[UNVERIFIED]`**：块扫描 −35% ⇒ 若扫描占机身 ~60%，**−8~12 µs**（c6 若真到 60~75 µs 带，这是 −15%）。
- **前提**：只在 c6 真机读数确认"臂已进且块扫描是主项"之后再做；若 c6 落在 60~75 µs，5 桶就是下一发首选。
- **风险**：桶数改 5 会动池构建的区域数（比改常量深），必须重跑 34/34 + p8 + `bn=40` 全组。
