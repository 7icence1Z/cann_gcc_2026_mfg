# 硬件 / API 面「已关闭」条目复审报告（revive-hw）

> 生成：2026-11-25（UTC+8）。作者：子代理 `revive-hw`。
> 唯一写入范围：`build/revive-hw/**`。**未修改任何既有文件**；未 `git add/commit/push`；未调用任何平台 API、未提交。
> 本机**无 NPU / 无 CANN** ⇒ 本报告内**没有一条新的真机读数**。所有 `[REAL PLATFORM]` 均引自 `build/shotlog.tsv` 的既有行（包名 + sid 可复核）；
> 其余一律 `[UNVERIFIED]` 并写明「依据 + 什么读数会推翻它」。

## 0. 证据等级定义（全表通用）

| 代号 | 含义 |
|---|---|
| `[REAL PLATFORM]` | 判题机真机读数，能追到 `build/shotlog.tsv` 的包名 + sid |
| `[REAL-PLATFORM-COMPILE]` | 判题机**编译器**日志原文（编译失败也可当"该 dtype 形态不存在"的硬证据） |
| `[LOCAL-SHIM-ABSENT]` | 关闭理由只是「本地 shim / 本仓文档里没这个 API」⇒ **不构成否证**，只说明本机看不到 |
| `[DOC]` | 官方文档逐字出处（附 URL），证明"接口存在且 A2 在支持列表里"，**不等于真机语义/性能** |
| `[INFERENCE]` | 纯推测、模型结论、或从别处外推 |
| `[IMPL-POOR]` | 做过一次/几次实验但实现不佳 ⇒ 证的是「那种写法」，不是「那条路」 |

三条复审口径（本报告反复用）：
1. **「文档里没有」≠「硬件上没有」**：本仓 `docs/`、`build/doc-api/`、各 shim 都是自建/摘录，零命中只能算 `[LOCAL-SHIM-ABSENT]`。本次外部核实把 4 条从"不存在"翻成"存在且 A2 支持"（`CumSum` / `Brcb` / `Sort`-族 / `Gatherb` uint32），把 1 条从"文档写了"翻成"**A2 明确不支持**"（`Scatter`）。
2. **「一次 RE」≠「API 不可用」**：同一个 API 在本仓既有 8/8 Pass 也有首格 RE（`CreateVecIndex<int32_t>`：Pass `v355` / RE `v374`、`v430`、`v610`）⇒ RE 证明的是"**这个位置/这个组合**炸"，不是"算子不存在"。
3. **裁定必须落到「能不能换成 µs」**：本仓已有两次"API 确实能用、但实测价值为零"的闭合读数（`v719` int32 `Adds` 可用；`v982` 造表向量化对判题机 = 0）⇒ 判"可复活"之后**还要过一遍收益关**。

## 1. 逐条复审表

| # | 条目 | 当初的关闭理由 | 证据等级 | 复审裁定 | 若可复活：API + 逐字签名 + 出处 URL | 预期收益量级 + 反证条件 |
|---|---|---|---|---|---|---|
| 1 | `int32` 向量算术"真机不可用" | 4 次首格 RE（`v365`/`v370`/`v371`/`v640`）⇒ 归纳成"int32 向量 ALU 整族不可用" | `[REAL PLATFORM]`（4 次 RE 属实）＋`[INFERENCE]`（**归纳是错的**）＋`[真机读数·千域云 910B2]`（云侧同类 RE 已归因为坏仪器 `driver27`，换 `driver2` 后 0 RE，**但无落盘日志**） | **部分可复活**：整族不可用的说法**已被本仓自己的读数推翻**；`Muls` / `ArithProgression` 两个具体形态仍 RE | 已证活的 int32 形态：`Adds`（`v719` 8 格全有读数）、`Duplicate`（`v940` L1581）、`Cast<float→int32>`（`v817`）、`Cast<int32→int64>`（`v580` rc=0）、`CreateVecIndex`（`v355` Pass）；**现成探针包**：`2_roxy/cloud24_accel/v781-probe-{adds32,cast32,muls32}`、`v777-probe-{adds,and,gather}`、`v778-probe-{dup32,dup64}` | 收益 **≈0**：`v982` 实测造表向量化对判题机 = 0（c1 −0.120 / c7 +0.140 / c8 +0.213 / c2 +0.387 µs，全在噪声内）。反证：若某发 `Adds`/`Muls` 造表包把 c1/c7/c8 三格同时压 ≥0.4 µs（重复性 ±0.05/±0.15/±0.05），本条翻回"值钱" |
| 2 | `Arange` / `ArithProgression` | 造表向量化的第 4/5 条逃路，`ArithProgression<int32_t>` 首格 RE；`Arange` 未试 | `[DOC]`（两条都存在过、A2 都支持 int32）＋`[REAL PLATFORM]`（`v371` RE） | **维持关闭（两条）**：`ArithProgression` 在 **910beta3 接口参考里已下架**（页号 `07_0856` 被 `Arange` 顶替）⇒ v370/v371 是"用了本版不支持的兼容符号"；`Arange` 是它的改名版 | `template <typename T> __aicore__ inline void Arange(const LocalTensor<T>& dst, const T firstValue, const T diffValue, const int32_t count)` — [910beta3 `07_0856`](https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0856.html)；`ArithProgression`（同一页号在 8.0 的位置）：`template <typename T> __aicore__ inline void ArithProgression(const LocalTensor<T> &dstLocal, const T firstValue, const T diffValue, const int32_t count)` — [8.0 `07_0856`](https://www.hiascend.com/doc_center/source/zh/canncommercial/800/apiref/ascendcopapi/atlasascendc_api_07_0856.html)，**910beta3 已无此条目**（见 §2.2） | **负价值**：`Arange` 官方实现原理逐字 = 「SetValue 扩充最大 8」+「Adds 倍长循环 7 次」⇒ **它就是 RE 现场的官方封装**，风险更高且官方不给任何性能数字。反证：若有人在 `Arange` 上拿到 ≥0.4 µs 的三格同号改进 |
| 3 | `Cast(LocalTensor<int64_t>, LocalTensor<int32_t>, …)` | "文档面/本地 shim 找不到该重载" ⇒ 当成不存在 | `[LOCAL-SHIM-ABSENT]`→**推翻**：`[REAL-PLATFORM-COMPILE]` rc=0 ＋ `[REAL PLATFORM]` 8/8 Pass | **可复活（实际上早已复活并在生产代码里跑）** | `Cast` 的 dtype 白名单含 `Tuple<int64_t, int32_t>`（`dav_c220/kernel_operator_vec_vconv_impl.h:975`，`v580-c3hunt` NOTES:60-61）；调用点 `v940-c2vec/op_kernel/radius.cpp` L1583/L1587 | **已兑现、无剩余额度**：`v940` 的整行 `Cast+DataCopyPad` 落盘就是它。反证：若某格出现 int64 行的低位/高位互换（WA）即说明该 Cast 语义有坑——`v860`-族 8/8 Pass 未出现 |
| 4 | `Gatherb` | 从未实测；`vector_api.md:218` 标 ISASI ⇒ "保守不用" | `[DOC]`（A2 √，但 **T 只支持 `uint16_t/uint32_t`**）＋`[INFERENCE]`（收益从未算过） | **需要一发实验才能定**（存在性已定，收益未定） | `template <typename T> __aicore__ inline void Gatherb(const LocalTensor<T>& dst, const LocalTensor<T>& src, const LocalTensor<uint32_t>& offset, const uint8_t repeatTime, const GatherRepeatParams& repeatParams)` — `…/atlasascendc_api_07_0234.html` | `[UNVERIFIED]` 预期收益 **0~0.3 均分**：它按 **32 B 整 DataBlock** 取，而我们要取的 `(x,y[,z])` 是 8/12 B ⇒ D=2 浪费 4×、D=3 浪费 2.7×；且 §17.1 置换类单价 1.19 cycle/lane。**反证条件**：千域云微基准若测得 `Gatherb<uint32_t>` ≥ 20 lane/cyc（32 B×8 块 ≤ 130 cycle），则 D=3 形态的取点代价可压到 `Gather` 的 1/3，本条复活 |
| 5 | `Sort`/`MrgSort`/`Sort32`/`TopK`/`Scatter`/`CumSum`/`Brcb` | "本仓 0 命中"（`s2-api.md` §7 零命中表）⇒ 当成不存在 | `[LOCAL-SHIM-ABSENT]`→**逐条推翻/修正**：5 条存在且 A2 支持，`Scatter` **A2 明确不支持**，`Sort32` 本版文档无此条目 | **分裂**：`Sort`/`MrgSort`/`TopK` 维持关闭（理由换成**契约禁止**）；`Scatter` 维持关闭（**A2 x**，硬关闭）；`CumSum`/`Brcb` **可复活** | `CumSum`：`template <typename T, const CumSumConfig& config = defaultCumSumConfig> __aicore__ inline void CumSum(LocalTensor<T>& dstTensor, LocalTensor<T>& lastRowTensor, const LocalTensor<T>& srcTensor, const LocalTensor<uint8_t>& sharedTmpBuffer, const CumSumInfo& cumSumInfo)` — `…/atlasascendc_api_07_0605.html`（A2 √，`cumSumInfo.inner*sizeof(T)` 须 32 B 整数倍）；`Brcb`：`template <typename T> __aicore__ inline void Brcb(const LocalTensor<T>& dst, const LocalTensor<T>& src0, const uint8_t repeatTime, const BrcbRepeatParams& repeatParams)` — `…/atlasascendc_api_07_0089.html`（A2 √，T 含 int32/uint32）；`Scatter`：`…/atlasascendc_api_07_0235.html`（**A2/A3 均 x**）；`Sort`：`…/atlasascendc_api_07_0842.html`；`MrgSort`：`…/atlasascendc_api_07_0847.html` | `CumSum` `[UNVERIFIED]` 0~0.4：A2 只有「逐行/逐列」算法（**Sklansky 二分仅 Atlas 350**）⇒ 2048 lane 前缀和仍要 ~8 步 `Add`（`build/xmask/REPORT.md` §2.1 的 512 cyc），且**它的产物只能喂 `Scatter`，后者 A2 不支持** ⇒ 组合链断点唯一。**反证条件**：千域云微基准测出 256 lane `CumSum` 总价 ≤ 100 cycle（即 >2.5 lane/cyc），则"逐命中标量取下标"这条 390 cycle/查询的链可以被整段换掉 |
| 6 | `blockCount = N` 批量短行 `DataCopyPad` | `arch-out` 撤回：格内查询号散开 ⇒ 只能 `blockCount=1` | `[DOC]`（`blockCount∈[1,4095]`、`DataCopyParams` 长度按字节）＋`[REAL PLATFORM]`（`v879` 非 32 B 倍数长度 8/8 Pass） | **可复活（但只在 grid / vec-gate 臂）**：撤回结论对 **cells 臂**正确，对 `RadiusGridScan`/`RadiusVecGateScan*` 属于**过度推广**（那里 `qs0..qs1` 连续 ⇒ 输出行连续） | `DataCopyPad(const GlobalTensor<T>& dst, const LocalTensor<T>& src, const DataCopyExtParams& params)`，`DataCopyExtParams{uint16_t blockCount; uint32_t blockLen(字节); uint32_t srcStride; uint32_t dstStride(32 B DataBlock); uint32_t rsv}` — `…/atlasascendc_api_07_0265.html`（本仓逐字摘录 `build/doc-api/CANN_API.md` L483-517）；同形先例 `build/gh-mine1/_raw/wuooo339_JustKernel/.../confusion_mul_grad.h` L516-570 | `[UNVERIFIED]` **≤0.2 均分**（**上限被实测钉死**：写回只占 c4 ≈2%（`v835`），写侧天花板 14~18 µs ⇒ `14/584.988 = 2.4%`，单格 +0.6 分、摊到 8 格 +0.08）。**反证条件**：若某发把 c4 从 585 µs 压到 <560 µs 且**未改算术/访存**，则说明写侧占比被低估，本条可上抬 |
| 7 | `DataCopyPad` 落盘 32 B 基址对齐 | `v604-msbulk` / `v606-kk512` / `v608-alignfill` 三发只差 0.03% ⇒ "对齐这条路没收益"；`v717` c6 RE 归因三个 4 B 基址越界 | `[REAL PLATFORM]`（三发读数 + `v717` RE + `v861/v862/v863` 三分法） | **维持关闭（且现在有硬规则）**：不是"没收益"，是**不合规就 RE**；合规则无收益 | 无（这是约束不是 API）。规则逐字见 `FACTS.md` §12.26 规则 1/2 | 收益 0。**本报告已当场核对**：`v863` 的 diff 逐字证明"命中数 1/3/7/21 ⇒ 长度 8/24/56/168 B ⇒ RE"，`v879` 的槽数先被 `(end+7)&~7` 量化 ⇒ 恒 64 B 倍数 ⇒ **不是反例**（§2.7 已结案） |
| 8 | `Duplicate<int64_t>` | 真机编译报错（dtype 白名单无 int64） | `[REAL-PLATFORM-COMPILE]` | **维持关闭**（硬） | 无。原文见 `v580-c3hunt/NOTES.md`:58「`current api support dtype combination is …`」；现役替代路径 = `Duplicate<int32>` → `Cast<int32→int64>`（`v940` L1581-1587） | 收益 0（替代路径已 8/8 Pass）。反证条件：无——这是编译器白名单，不是性能判断 |
| 9 | tensor-count 形式 `GatherMask` | "本仓文档/`s2-api.md` 找不到张量出参计数" | `[DOC]`（910beta3 页**只有两个原型**，都以 `uint64_t& rsvdCnt` 结尾） | **维持关闭（等级已从 `[LOCAL-SHIM-ABSENT]` 升级为 `[DOC]` 硬关闭）** | 无。两个原型见 `build/doc-api/CANN_API.md` L175-293 | 收益 0。**反证条件**：官方若在某新版本给出 `LocalTensor` 计数出参，`q-vs` 路线 1（N 查询共享一次压实）立刻复活 |
| 10 | per-query GM DMA 取命中（"`v378`"） | AGENTS §0.5.5 一句话"per-query GM DMA of hits（`v378`）" | **引用错位**：`v378-p6tail` 判题读数其实是 **Pass 26.806 / 18.660 µs**（11-20，当夜基线 ~30/20），它讲的是**空槽 `(-1,-1)` 尾填**，不是"取命中" | **需要一发实验才能定**（关闭理由在本仓找不到对应读数） | 无"per-query 取命中"的官方形态；官方参考实现（`build/refhunt/_driving/kernels__op_kernel__radius.cpp` L157-166）**同样读 `selectCnt` 当 `blockLen`** ⇒ "不读计数直接 DMA 出 GM" 在本仓唯一的书面依据 **是错的**（见 §2.10） | `[UNVERIFIED]` 0~+3.2 均分（若 `q-vs` 路线 6 成立）。**反证条件**：`v975-vslat` 若读出"447 lane 压实的边际价 ≈0（延迟价、可重叠）"，则本条变成唯一正确的路；若读出吞吐价 ∝ lane，则永久 0 |
| 11 | Cube (AIC) / `FixPipe` 算距离矩阵 | **只有模型结论，零测量**（AGENTS §0.5.5 自己写明"不许写成已关"） | `[INFERENCE]` | **需要一发实验才能定** ⚠️ 且**与 #12 耦合**：用 AIC ⇒ 必须 `MIX` 类型；而 `MIX` 强制 `workspace>0`（官方原文）⇒ 触发 #12 的 +920~1020 µs 惩罚 | `Mmad` 可用性见 AGENTS §4.5（上届实测 64³ f32 ≈149 ns/次，`SetMadType(MatrixMadType::NORMAL)` 必须写，否则 HF32 误差 6.9e-4 打穿 1e-4）；`FixPipe` 本报告**未取到逐字签名页**（见 §2.11 的缺口声明） | `[UNVERIFIED]` 上限 = c4/c5 的算术段（roofline 0.031 cycle/lane 已被 §16.2 作废，故不给数字）。**反证条件（先测后写）**：`FixPipe` 有效带宽探针 < 30 GB/s ⇒ 判死；且 #12 的惩罚若为真，则**任何** AIC 方案在 8 格上净负 |
| 12 | `workspace != 0` 换 scratch | 平台把 `workspace` 的 `aclrtMalloc` 计入耗时，实测 +920~1020 µs | `[REAL PLATFORM-上届·转述]`：**原始回执不在本仓**（`docs/research/judge_economics_econ2.md:27` 逐字承认"原始源码/回执不在本仓，只有两份转述"）；本仓 radius **从未违规**过（`currentWorkspace[0]=0`，host L154-156 已核） | **维持关闭**（本仓无新证据；且我们从未真正进入"强制 MIX"状态 —— 类型设置是死门，AGENTS §4(a)(c)） | 无（这是计费口径不是 API）。官方唯一相关约束：「纯 cube 或者纯 vec 算子强制设定 kernel type 为 MIX 类型时，`workspace` 的大小不能设置为 0」(`…/atlasascendc_api_07_0218.html`) | 收益 0（省不了）；**违规代价**按上届转述是 +920~1020 µs ⇒ 单格 100% 判死。**反证条件**：若 `v1011`-族（现已非零 workspace？见 §2.12）出现"`workspace>0` 但 ms 三格无惩罚"的读数，则转述口径作废 |

## 2. 逐条证据与最小实验

### 2.1 条目 1：`int32` 向量算术

- **4 次 RE 的原始行**：`v365-vtab`（sid `6affa94885ad43bbe08c02cb`，11-20 09:58，首格 RE、2–8 Skipped）、`v370-ixs`、`v371-ixarith`（sid `6affc3c185ad43bbe0bc8499`）、`v640-tabvec`（sid `6b0402a285ad43bbe042a61e`，11-23 17:09，RE 后 NOTES 写"造表线永久关闭"）。另有 `v374-vecidx`（`6affd6c0…`）、`v430-intab`（`6b00f738…`）、`v610-vecidx`（`6b03b5f7…`）三次 RE。
- **推导链条的三个断点**（本报告的核心结论）：
  1. **API 归因本身不一致**：`AGENTS.md` §0.5.1 记 `v371 = int↔float Cast`，而 `v371-ixarith/NOTES.md` 标题自述是「用 `ArithProgression<int32_t>` 造字节偏移表」；同文件 L9 又把 `v370` 描述成 `CreateVecIndex`。⇒ "4/4 死在不同 API"这个样本标签**至少有一处是错的**，按它归纳出的"整族"结论不成立。
  2. **同族里已有 5 个 8/8 Pass 的活形态**：`Duplicate<int32>`（`v580`/`v940`）、`Cast<float→int32>`（`v817` sid `6b05aab985ad43bbe02d94e4`，8 格全读数）、`Cast<int32→int64>`（`v580` 编译 rc=0）、`CreateVecIndex<int32_t>`（`v355-mkword-novec` sid `6aff85a785ad43bbe059eb49`，Pass、且当时就在稠密臂活代码里 —— `v365/NOTES.md` L59 逐字）、**`Adds<int32_t>`（`v719-tabdouble` sid `6b04679785ad43bbe0585bd0`，8 格全部有读数、无 RE/WA 标记；包内预登记判据原文"RE/WA ⇒ 造表向量化整族永久关闭"）**。
  3. 因此准确陈述只能是：**「`Muls<int32_t>` 与 `ArithProgression<int32_t>` 在本内核里各 RE 过一次；`Adds` 已实测可跑；`CreateVecIndex` 既有 Pass 也有 RE」**。`AGENTS.md` §0.5.1「这套工具链在本内核里 int32 向量算术真机不可用」以及 `build/qvslab/REPORT.md` §2 事实 7 需要**改口径**。
- **最小关闭/复活实验（1 发，可复用 `v719` 的骨架）**：把 `v719` 的 `Adds` 换成 **1 次 `Muls<int32_t>`**（表由标量 `SetValue` 造好，dst/src 32 B 对齐、偏移 0、`count = 64`），其余逐字节不动。
  - 期望：`Muls` 单独存在且无双表组合也能跑 ⇒ 历史 RE 是**位置/组合**问题。
  - **哪个读数算"维持关闭"**：任一格 RE。**哪个读数算"复活"**：8 格有读数 + prec=1。
  - ⚠️ **这个实验已经有人建好包了，不用再写**：`2_roxy/cloud24_accel/` 里已有 `v777-probe-adds`、`v777-probe-and`、`v777-probe-gather`、`v778-probe-dup32`、`v778-probe-dup64`、`v778-probe-ubcopy`、`v781-probe-adds32`、`v781-probe-cast32`、`v781-probe-muls32` 九个**单指令探针包**（做法正确：插一条**保语义**指令，随后用 `GatherMask` 重建真值 ⇒ 语义逐字节不变，只测"这条 API 能不能跑"）。它们的 NOTES 逐字写着同一句话：
    > 「今天早上 4 条「int32 向量算术 RE」全部由坏仪器 `driver27` 造成；换 `driver2` 后同类包 0 RE。本探针用 `verify` 判定该指令族是否真机可用（`mismatches=0` 才算可用）。不发炮（只花云机时间，不花判题额度）。」
  - ⇒ **验证成本从"1 发判题额度"降到"0 发（只花云机时间）"**，因为探针包已存在。这是我给本条目升级判定的唯一实质理由。
  - ⚠️ 但它们的**结果不在 `2_roxy/cloud24_accel/evidence/`**（那里只有 `v744`–`v769` 的 suite 日志，没有 `v777/v778/v781` 的）⇒ **探针建好但结果未落盘**，这条"坏仪器"结论目前只有 NOTES 里的自述，**没有可复核的日志**。引用时必须这么写。
  - ⚠️ 但**不论结果如何都不该发**：`v982-tabpair`（sid `6b067d3085ad43bbe0f2…` = `6b067d3085ad43bbe0f1b5de`）已实测 **float 域造表向量化对判题机 = 0**（c1 −0.120 / c7 +0.140 / c8 +0.213 / c2 +0.387 µs，均分 −0.45）⇒ 造表本身就没有钱。这条实验的全部价值只在于"解锁 CSR/空间重排"，而 §17.2 三条硬件律 + §12.22（"按空间重排点+分桶整族关闭"）已经说明那条链无价值。

### 2.2 条目 2：`Arange` / `ArithProgression`

- **`Arange` 逐字**（`…/910beta3/.../atlasascendc_api_07_0856.html`，本报告亲自 `web_fetch`）：`template <typename T> __aicore__ inline void Arange(const LocalTensor<T>& dst, const T firstValue, const T diffValue, const int32_t count)`；A2 支持类型逐字 `int16_t、half、int32_t、float`；`dst` 只需 `count*sizeof(T)`；**无 32 B 对齐约束、无长度上限**（实现原理第 3 条逐字「等差数列长度 64 以上的步骤：…不断循环直至达到等差数列长度为止」⇒ `AGENTS.md` §0.5.1 的引用准确，我之前担心的"64 元素上限"**不存在**）。
- **🔴 本报告的新发现（本条最硬的证据）：`ArithProgression` 在 910beta3 的接口参考里已经不存在了。**
  - 910beta3 的 [`索引计算`](https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0855.html)（`07_0855`）目录**只有两条**：`Arange`（`07_0856`）、`GetArangeMaxMinTmpSize`（`07_0857`）。
  - 而 CANN 8.0 商用版的 `07_0856` 是 [`ArithProgression`](https://www.hiascend.com/doc_center/source/zh/canncommercial/800/apiref/ascendcopapi/atlasascendc_api_07_0856.html)（父主题也是"索引操作"）⇒ **同一个页号被 `Arange` 顶替**，两页的"功能说明/实现原理/参数说明"逐字几乎相同（都写"8 个 `SetValue` + `Adds` 倍长"）。
  - ⇒ 结论：**`Arange` 就是 `ArithProgression` 在这一版的改名版**。
  - ⇒ 这也**解释了 `v370`/`v371` 为什么是 `Runtime Error` 而不是 `Compile Error`**：符号在同一工具链里还编得过（兼容头保留），但已不在本版支持清单里 ⇒ 运行时不保证。**这条比"int32 向量 ALU 不可用"精确得多，也彻底否掉了"再试一次 `ArithProgression`"的念头。**
- 判定：`Arange`/`ArithProgression` 都**维持关闭**，但理由要换成两条：① `ArithProgression` = 本版**已下架符号**（RE 现场）；② `Arange` = 同一条路的官方改名版，手法与 `v719` 已跑通的形状同构 ⇒ 不是"更危险的第五次 RE"，而是**收益已被 `v982` 实测为 0** 的重复劳动。
- 最小实验：不必做。已有 `v982`（float 域等价物）与 `v719`（int32 `Adds`）两个读数覆盖了它的全部价值面。

### 2.3 条目 3：`Cast(LocalTensor<int64_t>, LocalTensor<int32_t>, RoundMode, int32_t)`

- 关闭理由是"本地 shim 缺重载"——本仓 `v580-c3hunt` 与 `v940-c2vec` 都因此加了 `#if defined(FPGATE_LAND)` 的本地补丁（`v940/radius.cpp` L1411-1418），**真机宏不存在 ⇒ 真机走的是官方重载**。
- 硬证据：`v580/NOTES.md`:58-61 记「`Cast` 的白名单里 `Tuple<int64_t, int32_t>` **在册**（`dav_c220/kernel_operator_vec_vconv_impl.h:975`）⇒ 真机 `rc=0` 已证」；`v940` 在 c4/c5 8/8 Pass、prec 1（sid `6b066db385ad43bbe0cd380c`）。
- **残留未知（已被本报告收窄）**：原判断担心"非零偏移的 int64 视图"。代码事实：`o0row` 落在 UB 偏移 `16*1024+1024 = 17408`（32 B 整除），`o1row` 落在 `19456`（32 B 整除）⇒ **生产路径本身就是非零偏移的 int64 视图，且 8/8 Pass** ⇒ 该未知**已被既有读数覆盖**，无需再测。
- 裁定：条目应**从"关闭的 API"改成"在用的事实"**，并从待办里删掉。

### 2.4 条目 4：`Gatherb`

- 逐字（`…/atlasascendc_api_07_0234.html`，本报告亲自抓取）：`template <typename T> __aicore__ inline void Gatherb(const LocalTensor<T>& dst, const LocalTensor<T>& src, const LocalTensor<uint32_t>& offset, const uint8_t repeatTime, const GatherRepeatParams& repeatParams)`。
- **关键约束（本仓此前没有记过）**：A2/A3 的 `T` **只支持 `uint16_t` / `uint32_t`**（不是 fp32/int32）；`offset` 单位是**字节**且「偏移后的地址需满足 32 B 对齐」；每次迭代搬 **8 个 DataBlock**（=256 B），`repeatTime ∈ (0,255]`；`dstBlkStride/dstRepStride` 可配。
- ⇒ 用法只有一种：**按 32 B 整块散取**。我们的目标是取一个命中点的 `(x,y[,z])`（8/12 B）⇒ D=2 浪费 4×、D=3 浪费 2.67×，且需先把 id 换成字节偏移（`id*DD*4`，需要 int32 乘法 —— 见条目 1 的 `Muls` RE）。
- 最小实验（千域云，非判题机，1 次微基准）：`Gatherb<uint32_t>` 在 `repeatTime=32`（256 次取块）下计时。
  - 期望：若 ≥20 lane/cyc（256 B/iter ≤ 13 cycle）则"取块"与 `Gather` 同价；若 <5 lane/cyc 则永久关闭。
  - **判定口径**：D=3 时有效字节利用率 37.5% ⇒ 需要 ≥ **3× `Gather` 的吞吐**才不亏（§17.1：置换类 1.19 cycle/lane = 7.6× 算术价）。

### 2.5 条目 5：七件套

逐条（全部本报告亲自 `web_fetch` 核对过产品支持表）：

| API | A2 支持 | 逐字签名 | 对我们的意义 |
|---|---|---|---|
| `Sort` | √ | `template <typename T, bool isFullSort> __aicore__ inline void Sort(const LocalTensor<T>& dst, const LocalTensor<T>& concat, const LocalTensor<uint32_t>& index, LocalTensor<T>& tmp, const int32_t repeatTime)`（`07_0842`） | **契约禁止**：它按 score 降序排列 ⇒ 只能做"最近 K"，而题面是**扫描序 first-K**（`data/statements.md` L279 口径 + `AGENTS.md` §6）。用它取 K 必 WA |
| `MrgSort` | √ | `template <typename T, bool isExhaustedSuspension = false> __aicore__ inline void MrgSort(const LocalTensor<T>& dst, const MrgSortSrcList<T>& sortList, const uint16_t elementCountList[4], uint32_t sortedNum[4], uint16_t validBit, const int32_t repeatTime)`（`07_0847`） | 同上；且输入必须是 `Sort` 的产物（8 B `(score,index)` 对） |
| `TopK` | √（`07_0836`，本报告未取正文） | — | 同上（契约禁止） |
| `Sort32` | **本版文档「排序操作」11 条目里没有** | — | 本仓 0 命中 = 文档也没有 ⇒ 维持关闭（若要用得先找到它的页号） |
| `Scatter` | **x（A2/A3 明确不支持）** | `template <typename T> __aicore__ inline void Scatter(const LocalTensor<T>& dst, const LocalTensor<T>& src, const LocalTensor<uint32_t>& dstOffset, const uint32_t dstBaseAddr, const uint32_t count)`（`07_0235`） | **硬关闭**：产品表 `Atlas A2 训练系列产品 / Atlas A2 推理系列产品 = x`，并给出兼容样例要求手工适配 ⇒ "前缀和 + 内联 `Scatter` 压实"这条路在 A2 **不存在硬件指令** |
| `CumSum` | √（T 仅 half/float） | `template <typename T, const CumSumConfig& config = defaultCumSumConfig> __aicore__ inline void CumSum(LocalTensor<T>& dstTensor, LocalTensor<T>& lastRowTensor, const LocalTensor<T>& srcTensor, const LocalTensor<uint8_t>& sharedTmpBuffer, const CumSumInfo& cumSumInfo)`（`07_0605`） | **最有价值的一条**：`config.isLastAxis=true` 就是"按列前缀和"；`outputLastRow=true` 直接把**总数**输出成一个向量（省掉一次 `rsvdCnt` 标量读）；约束 `inner*sizeof(T)` 须 32 B 整数倍（2048 lane fp32 ✓）。**但 A2 只有逐行/逐列算法，Sklansky 二分仅 Atlas 350** |
| `Brcb` | √（T 含 int32/uint32） | `template <typename T> __aicore__ inline void Brcb(const LocalTensor<T>& dst, const LocalTensor<T>& src0, const uint8_t repeatTime, const BrcbRepeatParams& repeatParams)`（`07_0089`） | 上届前三名（eigh）真机大量使用（`docs/01` §9.1 #1/#5：`MulAddDst`+`BinaryRepeatParams{1,1,0,t_rep,0,1}`）。我们的 query 的 `y[0..2]` 目前靠 `SetValue` 广播？若如此，这条是**现成的每查询小常数** |

`CumSum` 的最小实验（千域云，1 次微基准）：`CumSum<float, {isLastAxis=true}>`，`cumSumInfo{outter=1, inner=256}`，`repeat` 1000 次取中位。
- **判定口径**：总价 ≤100 cycle（>2.5 lane/cyc）⇒ 可以替掉"逐命中标量取下标"（`build/qvslab/REPORT.md` §4 的 ≈390 cycle/查询）；≥512 cycle（= 手写 8 步倍增）⇒ 与 `build/xmask/REPORT.md` §2.1 的 Hillis-Steele 同价 ⇒ 无收益、关闭。
- ⚠️ **即使快也没用**：前缀和的产物要"按名次写回"，那一步是 `Scatter`，而 `Scatter` 在 A2 不存在 ⇒ **链断在最后一步**。除非把"按名次写回"换成 `Gather`+排序（回到契约问题）。⇒ 本条的真实裁定是 **"API 可复活、但下游缺件 ⇒ 需要一发实验才能定，且预期负"**。

**`Brcb` 的现状（代码核实，不是推测）**：`v940-c2vec/op_kernel/radius.cpp` L1141-1148 逐字是用**逐查询标量 `SetValue`** 建查询坐标表：
```cpp
qy0.SetValue((uint32_t)q, yf[0]);   // fp16 路径走 RadiusHalf2Float(yh[0])
qy1.SetValue((uint32_t)q, yf[1]);
if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }
```
`Brcb` 在我们内核里 **0 次使用**。它的天然位置不是替换这三行（那是"打包"不是"广播"），而是**将来 query-tile 路径里"把 8 条 query 的 y 一次铺成 8 个 DataBlock"**（上届 eigh 的用法逐字：`MulAddDst(mat[c], w[c], brcb_v, MASK, rows, BinaryRepeatParams{1,1,0,t_rep,0,1})`，见 `docs/01-前三名eigh代码研读-20260911.md` §9.1）。⇒ 它是 **query-tile 的配套件，不是独立杠杆**。

### 2.6 条目 6：`blockCount = N`

- `arch-out` 的撤回（`FACTS.md` §17.4 逐字）：「`blockCount = N` 一次搬 N 行」在 cells 臂里不可实现。整批行必须在查询号上连续，而格内查询号是散开的（L1590–L1595 的 `blockCount=1` 不是偷懒，是被格结构逼的）⇒ 属于 query-tile 后继架构。
- **本报告复核结论：这句话对它自己指的范围是对的，作为通则错了。** 代码事实：cells 臂的落盘在 `RadiusCellGroup`（`v940/radius.cpp` L1581-1596），每行一次 `DataCopyPad(g0, u.o0row, {1, kk*8, 0,0,0})` —— `blockCount=1` 确实由"格内查询号不连续"逼出。但**同一份内核的 grid 臂**（`RadiusGridScan` → `RadiusVecGateScan*`，c1/c3/c6/c7/c8 走这里）处理的是**连续查询区间 `qs0..qs1`** ⇒ 输出行 `o0 + q*k .. o0 + (q+1)*k` 是**连续且等距**的，`blockCount=N` + `dstStride=0` + `srcStride` 直接可用。**这就是"过度推广"的具体位置。**
- 官方先例逐字核对过（`confusion_mul_grad.h` L516-570）：`blockCount=(uint16_t)count`、`blockLen=cols_*sizeof(T)`、`srcStride=0`、`dstStride=(pitch-packed)/16`、`isPad=true`、`rightPadding=packed-cols_`，注释「Independent short rows are batched only by dtype, capacity and alignment」。⇒ 形态成立。
- **收益天花板（实测钉死）**：写回只占 c4 ≈2%（`v835`）、写侧 14~18 µs（§17.4）⇒ 即使写侧归零，c4 也只 +0.6 分、摊 8 格 +0.08。⇒ **不值得单独发炮，只能作为 query-tile 的配套阶段。**
- 最小实验（若仍要发）：在 grid 臂把"逐查询 1 次 `DataCopyPad`"改成"每核 1 次 `blockCount=(qs1-qs0)`"。
  - **判定口径**：c1 从 8.850 掉到 ≤8.60（>0.25 µs，是重复性 ±0.05 的 5 倍）⇒ 有效；否则关闭。

### 2.7 条目 7：32 B 规则（含一处必须复核的矛盾）

- 旧裁定："三发只差 0.03% ⇒ 对齐没收益"。**这不是对齐的错**：`v604`（`6b03075685ad43bbe04a5ac2`）`10.363 / 7.787 / …`、`v606`（`6b030bcc85ad43bbe0555610`）`9.897 / 7.213 / …`、`v608`（`6b03103d85ad43bbe06070b2`）`9.730 / 7.430 / …` 都是在**"已经合规"的前提下换写法**，所以量到的是写法的价格（≈0），不是对齐的价格。
- 对齐的真实价格是 **RE**：`v717-spfix`（sid `6b046ea185ad43bbe06a26e3`）c6 RE，`FACTS.md` 归因三处 4 B 基址；`v861/v862/v863` 二分把 c4 RE 拆成两条独立规则（长度 32 B / 位图切片 256 元素）。
- **本报告已当场消掉一处疑似矛盾（0 发，逐行 diff）**：我先前怀疑「`v879` 用 `blockLen = nh*8`（24/56/168 B）8/8 Pass」与 `FACTS.md` §12.26 规则 1「`blockLen` 必须 32 B 整数倍」互斥。**diff 结果：规则 1 成立，`v879` 不是反例。**
  - `v863-qtile-fix32` 相对 `v861-qtile` 的唯一改动（`Compare-Object -SyncWindow 8` 输出，逐字）：
    > `[v863 修复 2] DataCopyPad 只对齐了起点、没对齐长度：原式 blen=(c1-b0)*8，c4（k=64）实测命中数常为 1/3/7/21 ⇒ 长度 8/24/56/168 B，非 32 B 倍数 ⇒ 真机 RE`
    > `（本仓唯一外发先例 v809 是 kk*8，k%8==0 ⇒ 恒为 32 B 倍数 ⇒ 没有"非 32 B 倍数长度"的先例）`
    > 修法：`const int nb = ((c1-b0) >> 2) << 2;` 块长向下取 4 元素（32 B）整数倍，**尾部最多 3 槽改标量写**（`a.o0[base+j] = r0.GetValue(j)`）。
  - `v879` 侧的真相：它的落盘槽数先被量化成 8 的倍数（`radius.cpp` L1377-1378 `int end = used+(int)count; used = (end+7)&~7;`），再在 L1604-1605 用 `blockLen = kk*8` ⇒ **恒为 64 B 的整数倍**，从来不是"非 32 B 倍数长度"。
  - ⇒ **§2.7 从"待复核矛盾"改判为"已核实：规则 1 真、`v879` 合规"**；`FACTS.md` §12.26 与 `build/revive-hw` 无冲突，无需再加实验。
- **但顺手挖出一个新的未知面（只影响条目 6）**：`v861`/`v863` 里有一条 **`blockCount = 8` / `blockLen = 4` 的 strided 取数**（L1078、L1208，`DataCopyPad(c0, gx[0], cpp, ppp)`），源码自注逐字「**未经真机验证**；快一点，只在 0 路读数可归因后才可切」（L925、L1072）。⇒ 「`blockCount=N` + 4 B 短行」在**取数侧**是官方允许（`DataCopyPad` 的 `blockLen` 以字节计、无倍数要求，只有 pad 语义要求 `isPad`/`rightPadding` 配对）、但在**本仓从未跑过任何一发**。条目 6 若复活，这一格是它自己的未知，与落盘规则无关。

### 2.8 条目 8：`Duplicate<int64_t>`

- 关闭理由属实且是**编译期**：`v580-c3hunt/NOTES.md`:58 记判题机编译错误原文 `current api support dtype combination is …`；`:60-61` 记替代路径 `Duplicate(int32)` → `Cast(int32→int64)`，且 `Cast` 的 `Tuple<int64_t,int32_t>` 在册（`dav_c220/kernel_operator_vec_vconv_impl.h:975`）。
- ⇒ 硬关闭，且替代路径已在 `v940` L1581-1587 生产使用、8/8 Pass。**没有可复活的余地**，除非官方新版本扩表。
- **⚠️ 版本警告（本报告新增）**：`2_roxy/cloud24_accel/v778-probe-dup64` 就是一个 `Duplicate<int64>` 探针，其判据写「`RUN rc=0` ⇒ 该 API 真机可用」。**即使它在云上 rc=0，也不能推翻本条**：云机是 **CANN 9.0.0**，判题机是 **910beta3**，编译期白名单按版本走。⇒ 引用这类云上 rc=0 时必须同时写明 CANN 版本差，否则会得出"判题机也能跑"的错误外推。

### 2.9 条目 9：tensor-count `GatherMask`

- `…/atlasascendc_api_07_0268.html`（本仓逐字摘录 `build/doc-api/CANN_API.md` L175-293）只有两个原型，**都以 `uint64_t& rsvdCnt` 结尾**，差别仅在 `src1Pattern` 是 `LocalTensor` 还是 `uint8_t`。
- ⇒ 「N 条查询共享一次压实」在"读出计数"这个意义上**是 API 不可能**（`build/qvslab/REPORT.md` §2 的推导正确，本报告复核同意）。维持关闭，等级升级为 `[DOC]`。

### 2.10 条目 10：per-query GM DMA 取命中

- **引用错位（硬事实）**：`AGENTS.md` §0.5.5 把这一条挂在 `v378` 名下，但 `build/shotlog.tsv` 的 `v378-p6tail` 行是 **`Pass prec=1 26.806us / 18.660us`（8 格全 Pass）**，且包内 NOTES 的主题是**空槽 `(-1,-1)` 尾填**（`P6_TCH` 模板铺底 + 门控 `p6need>=512`）。
- 真正的负读数在 `v378/NOTES.md` §0 第 2 条：devlab 30 格 A/B，「逐查询 pad 填空槽」**+1.06…+2.50 µs、20–29/30 同号 ⇒ 真机为负**。证据等级 = **`[真机读数·devlab]`（不是判题机）**，且它说的是**空槽尾填**，与"取命中"不是一个东西。
- **又一处必须撤回的引用**：`build/qvslab/REPORT.md` L78-79 写「官方参考实现……`GatherMask` 之后**不读计数**、直接两次 `DataCopyPad` 出 GM」。本报告逐字读了 `build/refhunt/_driving/kernels__op_kernel__radius.cpp` L157-166：**它读了 `selectCnt`**，并用它当 `blockLen`：
  ```cpp
  GatherMask(indexXTensor, indexXTensor, maskUint32, true, numBatchPointsX, {1, 1, 0, 0}, selectCnt);
  ...
  DataCopyExtParams outCopyParams {1, static_cast<uint32_t>(selectCnt * sizeof(float)), 0, 0, 0};
  DataCopyPad(outTempGm[outputGmOffsetX + numOutputPoints], indexXTensor, outCopyParams);
  ```
  ⇒ "官方不读计数"这个论据**不存在**；官方参考实现与 `v378`-族一样要读计数。`qvslab` 的结论（"V→S 从 1 降到 1/N 不可能"）**仍然成立**，但它的**最强论据之一作废**，需换成 §2.9 的纯 API 论证。
- 裁定：**需要一发实验才能定**（等价于 `q-vs` 路线 6 / `v975-vslat`）。判定口径见条目 10 表行。

### 2.11 条目 11：Cube / `FixPipe`

- 现状：**零实测**。仓库里唯一相关的量化只有 AGENTS §4.5（上届 `Mmad` 64³ f32 ≈149 ns/次、库接口 59–90 ns/次、`SetMadType(NORMAL)` 必写否则 HF32 6.9e-4 打穿 1e-4）。
- **本报告未能取到 `FixPipe` 的逐字签名页**（未在任何 `docs/`、`build/doc-api/`、`build/research/cann-api/` 中找到该 API 的摘录）。⇒ **本条目的"可复活"表项留空是诚实的**：按纪律，没有逐字签名的条目**不许进实现清单**。
- **与 #12 的耦合（本报告新增的结构性判断）**：走 AIC 必须 `MIX` 类型；官方对 MIX 的约束是「`workspace` 的大小不能设置为 0」⇒ 若 #12 的 +920~1020 µs 为真，**任何 Cube 方案在全部 8 格上净负**，连测都不用测。⇒ **#11 的前置门是 #12，不是性能。**
- 裁定：**需要一发实验才能定**，且该实验的前置 = 先廉价核实"`workspace>0` 是否真的罚 900 µs"（本仓无此读数，见 #12）。

### 2.12 条目 12：`workspace != 0`

- 证据链核查结果：本仓**没有任何一条 radius 的判题读数**证明这件事。`+920~1020 µs` 的出处是上届（eigh）的转述，而 `docs/research/judge_economics_econ2.md:27` 自己写明「原始源码/回执不在本仓，只有两份转述」⇒ 等级只能是 `[REAL PLATFORM-上届·转述]`。
- 且我们**从未处于"强制 MIX"状态**：`AGENTS.md` §4(a)(c) 已证 `KERNEL_TASK_TYPE_DEFAULT` 在 Tiling 模板编程下不生效 ⇒ 我们写 `MIX_AIV_1_0` + `workspace[0]=0` 却从不报错，正是因为它没生效。
- ⇒ 维持关闭。**唯一可复活路径 = 条目 11（要用 AIC）**，而那条路的第一道门就是"先证伪 +920~1020"。
- **附带核实（本报告新做）**：本仓最新的两个包 `v994-nbpipe` 与 `v998-vecout` 的 `op_host/radius.cpp` L154-156 / L155-156 逐字仍是 `size_t* currentWorkspace = context->GetWorkspaceSizes(1); currentWorkspace[0] = 0;`，并带注释「workspace 严格 0 —— 本算子不需要任何跨核中转，一个字节都不申请」⇒ **"从未违规"这个事实在最新代码上仍然成立**，条目 12 的关闭不是靠旧证据撑着。

## 3. 按「复活价值 ÷ 验证成本」排序

成本 = 需要几张发炮额度（1 发 ≈ 10 min）或几次千域云微基准（¥3.58/h）。价值用**均分**（8 格等权）表示，全部 `[UNVERIFIED]`。

| 名次 | 条目 | 验证成本 | 预期价值（均分） | 比值 | 一句话 |
|---|---|---|---|---|---|
| **1** | **#3** `Cast<int64,int32>` | **0 发**（已在生产） | 0（已兑现） | — | 只是把"关闭"改成"在用"，防止后人重复调研；**它的附带价值是"非零 32 B 偏移的 int64 视图"这个残留未知已被 `v940` 的 8/8 Pass 覆盖** |
| **2** | **#5-Brcb** | **0 发**（改 1 处广播即可随其他包发） | 0 ~ +0.15 | 中 | A2 √（T 含 int32/uint32）、上届前三名同平台真机大量使用；但**在我们内核里 0 次使用**，天然位置是 query-tile 的"8 query 一次铺 8 个 DataBlock"⇒ 是配套件、不是独立杠杆（§2.5 末） |
| **3** | **#6** `blockCount=N`（grid 臂） | **1 发** | ≤ +0.08~0.2（上限被 `v835`/§17.4 钉死） | 中低 | 便宜、低风险，但**单独发炮不够格**（门槛 +0.5）⇒ 只能进 query-tile 配套；且它自带一个新未知：4 B 短行**取数**本仓从未跑过（§2.7 末） |
| **4** | **#10** per-query GM DMA / `q-vs` 路线 6 | **1 发**（`v975-vslat`） | 0 ~ **+3.2**（区间极宽） | **中高** | 唯一可能"量级"变化的一条；判据是"447 lane 压实的边际价是延迟价还是吞吐价" |
| **5** | **#5-CumSum** | **1 次微基准**（¥~4） | 0 ~ +0.4 | 中 | A2 只有逐行/逐列算法（Sklansky 仅 350）；且产物必须喂 `Scatter`（A2 x）⇒ 大概率负 |
| **6** | **#4** `Gatherb<uint32_t>` | **1 次微基准** | 0 ~ +0.3 | 中低 | 32 B 整块粒度 + D=3 仅 37.5% 利用率 ⇒ 需要 3× `Gather` 吞吐才不亏 |
| **7** | **#11** Cube / `FixPipe` | **1 发探针 + 前置 #12 核实** | 未知（不给数字） | 低 | 前置门是 #12 的 900 µs 惩罚；不先证伪它，测带宽毫无意义 |
| **8** | **#1** int32 向量算术 | **0 发**（判题额度）= 探针包**已经建好**（`v781-probe-muls32` 等 9 个），只需在云机上跑 `verify` | **≈0**（`v982` 已实测造表无收益） | 极低 | 结论翻不翻都值不上钱：真正的钱在"能不能解锁 CSR/空间重排"，而那条族已按 §12.22/§17.2 关闭 |
| **9** | **#2** `Arange` | **0 发**（不必做） | 负 | — | 它就是 `v719` 那条路的官方封装，收益面已被 `v982` 覆盖 |
| **10** | **#8** `Duplicate<int64>`、**#9** tensor-count `GatherMask`、**#12** `workspace` | — | 0 | — | 硬关闭（编译白名单 / 官方只有两个原型 / 上届转述 + 我们从未违规）。**不要再花任何额度** |

## 4. 本次复审推翻 / 需要改口径的既有说法（清单）

| # | 既有说法（出处） | 复审结论 |
|---|---|---|
| 1 | 「这套工具链在本内核里 int32 向量算术真机不可用」（`AGENTS.md` §0.5.1） | **错**。`Adds<int32>`（`v719` 8 格全读数）、`Duplicate<int32>`、`Cast<float→int32>`（`v817`）、`Cast<int32→int64>`（`v580` rc=0）、`CreateVecIndex<int32>`（`v355` Pass）都活着 ⇒ 只能逐形态陈述 |
| 1b | 云侧「int32 向量算术 4 条 RE」（`v774-api32` 的 rc=507015 一系） | **已归因为坏仪器**：`2_roxy/cloud24_accel/v781-probe-*/NOTES.md` 逐字「4 条「int32 向量算术 RE」全部由坏仪器 `driver27` 造成；换 `driver2` 后同类包 0 RE」。⚠️ 但**无落盘日志**（§5 第 5 条），且它与判题机的 4 次 RE **不是同一个仪器**，不能互相解释 |
| 2 | 「`v370 = ArithProgression`、`v371 = int↔float Cast`」（`AGENTS.md` §0.5.1） | **与包内自述冲突**（`v371/NOTES.md` 标题 = `ArithProgression<int32_t>`）⇒ 4 次 RE 的 API 归因表需重做 |
| 3 | 「`Arange` 风险更高（int32）」（`AGENTS.md` §0.5.1） | **要改**：`Arange` 内部 = 8 `SetValue` + 倍长 `Adds`，而 int32 `Adds` 已实测可用 ⇒ 它风险**低**、但收益也**低**（`v982`） |
| 3b | 「`ArithProgression` 是 A2 官方支持的高阶 API，只是 int32 形态真机 RE」 | **要改**：910beta3 的「索引计算」目录只剩 `Arange` + `GetArangeMaxMinTmpSize`，**`ArithProgression` 已被 `Arange` 顶替同一页号（`07_0856`）** ⇒ `v370`/`v371` 的 RE（而非 CE）最可能是"兼容符号、本版不保证"（§2.2） |
| 4 | 「`Scatter`/`Gatherb` 标 ISASI ⇒ 保守不用」（`vector_api.md:218`） | **`Scatter` 应升级为硬关闭**（`07_0235` 产品表 A2/A3 = x）；`Gatherb` 反而在 A2 √（但只 `uint16/uint32`）⇒ 两条要分开写 |
| 5 | 「`Cumsum` 从来不是 API / 本仓零命中」（`s2-api.md` §7、`build/qvslab/REPORT.md` §3 路线 5） | **错**：`CumSum` 是官方高阶 API，A2 √（`07_0605`）⇒ "路线 5 因 `Cumsum` 不存在而判死"这个理由作废（结论可保留，理由要换） |
| 6 | 「官方参考实现 `GatherMask` 之后不读计数」（`build/qvslab/REPORT.md` L78-79） | **错**：`refhunt/_driving/...radius.cpp` L157-166 读了 `selectCnt` 并用它当 `blockLen` |
| 7 | 「per-query GM DMA of hits（`v378`）已闭」（`AGENTS.md` §0.5.5） | **引用错位**：`v378` 判题是 Pass；负读数在 devlab 的"空槽尾填"上 |
| 8 | 「`DataCopyPad` 长度必须 32 B 整数倍」（`FACTS.md` §12.26 规则 1） | **本报告核实后维持**：`v863` 的修复注释逐字给出"命中数 1/3/7/21 ⇒ 长度 8/24/56/168 B ⇒ RE"；`v879` 因槽数被 `(end+7)&~7` 量化而**不是反例**（§2.7） |
| 9 | 「`blockCount=N` 只在 query-tile 后继架构里可行」（`FACTS.md` §17.4） | **对 cells 臂正确、作通则错**：grid/vec-gate 臂的查询区间连续 |
| 10 | `+920~1020 µs` 的 `workspace` 惩罚 | **本仓无可追回执**，只有上届转述（`judge_economics_econ2.md:27` 自认）⇒ 引用时必须带"转述"标签 |

## 5. 本报告的缺口（诚实登记）

1. **`TopK` 正文页（`07_0836`）、`FixPipe` 逐字签名页**：未取到 ⇒ 表中这两格留空。按纪律，**没有逐字签名的条目不进实现清单**。
2. ~~`ArithProgression` 的官方页号~~ —— **已核实并升级为一条结论**：910beta3 已无该条目，页号 `07_0856` 现为 `Arange`（§2.2）。
3. ~~`v1011`-族以后的 host `workspace` 取值~~ —— **已核实**（`v994`/`v998` 仍严格 0，见 §2.12 末）。
4. **物体层面未做的两件事**：① ~~`v861`/`v863` 的源行 diff~~ —— **已做完，结论见 §2.7**（规则 1 成立）；② 「`blockCount=N` + 4 B 短行」在**取数侧**的合法性（`v861` L925/L1072 自注"未经真机验证"）⇒ 条目 6 复活前必须先过这一格。
5. **`v777/v778/v781` 九个 API 探针包的运行结果未落盘**：`2_roxy/cloud24_accel/evidence/` 里只有 `v744`–`v769` 的 suite 日志，没有这九个探针的 verify 输出。它们 NOTES 里那句「4 条 int32 RE 全由坏仪器 `driver27` 造成」**目前只有自述、没有可复核日志** ⇒ 引用时必须带这个限定。
6. 本报告**没有**提交任何实验，也**没有**新建变体包、没有调用平台 API、没有 `git` 操作。
