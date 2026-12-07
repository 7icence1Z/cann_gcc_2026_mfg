# 「Cube 分块距离矩阵 + 边界精确复核」阶段 0 可行性

> **边界**：本轮只**新增** `build/cube_matmul/FEASIBILITY.md`。未建 `ops/radius/v577-cube-matmul/`（阶段 0 判死即停，按指令不写 kernel）、
> 未发判题炮、未跑真机、未 `git add/commit/merge/rebase/checkout/reset/stash`、未改 `ops/radius/` 任何既有包、未碰 `data/ tools/ docs/ refs/ handoff/ours/ .secret/ AGENTS.md`。
>
> **标注口径**：`[V]` = 本仓真机/真芯片读数或有文件名+行号的硬事实；`[U]` = 离线推算，必须带依据与反证条件。
> 凡计时一律 `[UNVERIFIED]`——本轮**没有一发判题、没有一秒真机**。
>
> **基线**：c4 现 **1332.853 µs**、`tbest` **99.879 µs**（13.34×）；砍半目标 **≤666 µs**。
> c4 形状（`build/research/bigcell/REPORT.md` §1，由 `v437-mprobe` + `v438-pchunk` 真机反解）：
> fp32 / D=2 / K=64 / 单批 `!seg` / `m≈2.60e4` / `NB=2048` / **pair 数 1.495e8** / 槽数 1.664e6 / out 26.62 MB / 命中密度 ρ=1.10%（每查询扫 5816 点即收满 64）。

---

## 0. 判决

**死。**

一句话：**这条路线只能替掉 c4 那 393 µs 的 `d²` 链，却必须新增 149.5 MB×2 的 int8 掩码 GM 往返（实测 650 GB/s ⇒ 460 µs）——掩码往返比它替换掉的东西还贵；把活跃集减半、AIC/AIV 严格乒乓、`GatherMask` 5 lane/cyc、写端走 DMA、`deqScalar` 生效、AIC 臂能跑（外加真 fp32 与"活跃表向量压紧"）这八件未验的事全部按最好值兑现，才勉强贴到 **688 µs**（对 666 已是零余量），其中任何一件不成立就是 900–1500 µs。**

裁决不需要"物理不可能"：**八项未验条件同时成立的期望值是负的**，而判题门禁是**均分 +0.5**（c4 砍半只值 +0.522，见 `bigcell` §10）⇒ 这条路线必须**一次全对**，没有任何容错空间。再叠上判题平台上 AIC 臂"有活就 RE"（4/4 实证，§1.4），**连验证都要先花一发去赌**。

---

## 1. 四个致命问题

### 1.1 Q1 舍入顺序：边界复核能不能兜住全部翻转？

**结论：能兜住（逻辑上完备），但代价不在"翻转"，在"带有多宽"；而这条路上真正的雷不是 fp32 求和顺序，是 `d²` 换成了 Gram 式、以及 int8 导出的量子化带。**

#### (a) 误差模型与 eps 推导

Cube 算的是 `d² = ||x||² + ||y||² − 2x·y`，与 golden/我们标量式的 `Σ(x_j−y_j)²` **不是同一个公式**（不只是求和顺序不同）。设 `R = max(|x|,|y|)`、`u` = 单位舍入：

| 输入/Cube 模式 | `u` | eps = 12u·R²（绝对误差上界） | 带内比例 ≈ 19u |
|---|---|---|---|
| 真 fp32（`SetHF32Mode(DISABLE)` 真生效） | 2^-24 = 5.96e-8 | 7.2e-7·R² | **1.1e-6**（全表约 170 点，≈2 µs） |
| HF32 / 输入降到 fp16 | 2^-11 = 4.88e-4 | 5.9e-3·R² | **9.2e-3**（约 1.4e6 点，≈0.3–1 ms 标量复核） |

推导：`d²_gram` 的三项（`||x||²`、`||y||²`、`2|x·y|`）各 ≤ 2R²，K 补到 16 ⇒ 树形累加 `γ_k ≈ log2(16)·u = 4u`，加三项与最后一次减法取 `12u`；带内比例 = 环带面积/窗口面积 = `2π·eps/(2R)² = 6πu ≈ 19u`（D=2、点均匀、窗口尺度 ~ R 时**与尺度无关**）。

#### (b) 复核集合的完备性是**对的**

复核集合取 `{|d²_cube − r²| ≤ eps}`。若某点两式判据符号不同，则必有 `|d²_cube − r²| ≤ |d²_cube − d²_scalar| ≤ eps` ⇒ **所有翻转点必在带内**，带内逐点用现行标量式（8/8 Pass 的那个）重算即恢复 golden 判据。这一步没有漏洞，是这条路唯一在数学上干净的部分（`d2 <= r*r` 是闭区间，带内取 `≤` 即可）。

#### (c) 🔴 三个真正会咬人的地方

1. **Gram 式不是平移不变的。** 上式"带内比例 ≈ 19u"**只在坐标偏移 C ≲ 窗口尺度 w 时成立**；若所有点聚在离原点很远的角落，误差按 `12u·C²` 涨、窗口面积按 `w²`，带内比例 ≈ `75u·(C/w)²`。`C/w = 100` 时 fp32 就已经 100%（全部点都要复核）。**题面不约束坐标范围，本仓也没有 c4 的坐标分布读数** ⇒ 这个 `(C/w)²` 是 Q1 最大的未知量。
2. **int8 导出的量子化带是硬地板，与精度无关。** 三态 `code = RNE(saturate((d²−r²)·2^n))` 的 `code==0` 带 = `0.5·2^-n`，`n` 由动态范围定 ⇒ `build/devlab/C2UB.md` §6.4 的 CPU 仿真是 **0.2–2.3%**（随窗口 `max_d/r` 变）。**哪怕 Cube 是完美 fp32，复核量也是 0.2–2.3% of 1.495e8 = 3e5–3.4e6 点**：
   - 若按"命中块整段重跑向量链"（64 lane 粒度，0.2% ⇒ 12% 的块）⇒ **47 µs**；2.3% ⇒ 77% 的块 ⇒ **303 µs**。
   - 若按逐点标量复核（3 次 `GetValue` 7.4–9.4 cyc + 算术 ≈ 45 cyc/点）⇒ **177 µs–2 ms**。
   ⇒ 复核本身就要吃 **50–300 µs**，不是零头。
3. **"真 fp32"没有任何证据。** 本仓唯一在真机跑通的 Cube 是 `build/devlab/c2ub/q8_k.cpp`，它把 `B[k][j]` 设成 `k == j%16` 的 0/1 选择子，使 `C[i][j] = A[i][j%16]` **零累加舍入**——这个值工程**分不出 fp32 与 HF32**。`SetHF32Mode(HF32Mode::DISABLE)` 被调用了，但它的效果**从未被验证**（`build/devlab/C2UB.md` §6.3 只裁了 int8 编码，没裁 fp32 位宽）。

### 1.2 Q2 workspace：能不能严格 0？

**结论：严格 0 **只能靠把 `out` 借来当环缓冲**，而这条路是新的、未验的、且和写端时序绑死；走 `workspace` 是**结构性不可用**，不是"要交罚金"的问题。**

硬的链条（每一步都有出处）：

1. **Cube 的结果出不了 AIC 的私有内存**：`dav_c220` 的 `L0C→UB` 是**空实现**（`asc/impl/basic_api/dav_c220/kernel_operator_fixpipe_v2_impl.h:186-196` 只有 `(void)dst; (void)src;` + `ReportNotSupport`；`isToUB` 字段被 `#if __NPU_ARCH__ == 3510` 包着；`copy_matrix_cc_to_ub` 只在 3510/m300/m310 有定义）。`L0C→L1` 存在但 AIC 的 L1 对 AIV 不可见。⇒ **AIC→AIV 只能过 GM** `[V]`。
2. **中转缓冲的量级**：每核活跃查询最多 650、每 j 块 64 列 ⇒ 每核每块 `650×64 = 41.6 KB`，双缓冲 83 KB，40 核 **3.3 MB**。
3. **`out` 装得下**：c4 的 `out` 是 26.62 MB，每核 665 KB，3.3 MB 全局绰绰有余。`out` 是本核**唯一可写且 MTE 合法**的 GM（`x/y` 只读）。
4. **`workspace` 走不通，有两条独立死因**：
   - `workspace` 指针**可标量读、MTE 读它就是 `0x800000` invalid GM**——本仓真机三发（`v453_s0b` / `v455_s0e` / `v457_dump`，`build/devlab/notes/PORTAL_STATE.md:671-672`）`[V]`。⇒ **AIV 根本读不回 mask**，这比罚金更硬。
   - 即使用不上"读"，只按纪律算：workspace≠0 ⇒ **+920~1020 µs**（本仓常设口径，`PORTAL_STATE.md:672`、`build/hostwin/g_section_tmpl.md:52`）⇒ 一刀处死。⚠️ 出处备注：该常数是上届 `eigh` 的**二手转引**（`build/_reuse22/REPORT.md:170-172` 自己标注过），但本轮的判决**不依赖它**——第 4 条第一项（MTE invalid GM）已经是终局。
5. **`out` 别名这条路的新风险**（`build/devlab/notes/WRITE_END.md:239` 已标"有别名风险 ⇒ 未"）：需要保证"最后一次 mask 读"发生在"该区域最终槽位写"之前，且 8 个 case 同进程是否共用输出基址未知。**这是 Q2 唯一活口，但它不救账（见 §2）。**

### 1.3 Q3 扫描序：块按 j 升序 + first-K，会不会把并行度掐死？

**结论：并行度不会被掐死，但"活跃集减半"这个唯一红利要付**每块严格交替**的代价——AIC 与 AIV 变成 91 轮乒乓，这才是它的真实形状。**

- **块 `j` 范围**：`j ∈ [b·64, (b+1)·64)`，`b = 0 … 90`（5816 点 / 64 ≈ 91 块；`build/research/c4/REPORT.md` §2.1：每查询扫 5816 点、2.84 个 NB 块、ρ=1.10%）。
- **核间划分**：查询按核切（每核 650 条），**核间零耦合**；每核内 91 个 j 块**串行**（first-K 的升序语义要求）。tile = 64 查询 × 64 点，每核每块 `650/64 = 10.2` 个 tile ⇒ **AIC 利用率不是问题**（不是"20 个 AIC 抢 10 个 tile"，而是每个 block 各有 10 个 tile）。⇒ **串行化不吃并行度**，这是这条路唯一被夸大的"死因"，我给它平反。
- **块内升序展开**：tile 一次吐 64 列，AIV 按列升序扫、命中就压紧到槽；每查询在块边界最多多收 63 个命中，展开时截到 K 即可（**无害**）。
- **真实代价（这才是 Q3 的要害）**：
  1. **严格乒乓**：`b+1` 块要算哪些查询，取决于 `b` 块展开后的命中计数 ⇒ AIC 不能在 AIV 展开 `b` 时去算 `b+1`。⇒ 每核总时长 = Σ_b [`AIC(b)` + `AIV(b)`]，**不能重叠**。`AIC(b)` ≈ 11 tile × (Mmad 2 tick + Fixpipe 16 tick) ≈ 198 tick ≈ 1.2 µs；`AIV(b)` = `650×64 = 41600` lane / 5 lane/cyc = 8320 cyc ≈ 4.6 µs；加跨核 flag ~0.3 µs ⇒ **6.1 µs × 91 = 557 µs**。
  2. **活跃表压实**：每块要把 650 条查询里还没收满的那些重新压紧（91 块 × 650 = 5.9e4 次/核）。**标量做 = 5 ns×5.9e4 = 296 µs（自杀）**；向量压紧 = ~10 µs。这个 296 µs 的档位差，是本设计里最容易被漏掉的一项。
  3. **tile 填充浪费**：活跃数掉到 <64 时，64×64 tile 仍在导满 4096 B ⇒ 导出量从 149.5 MB 涨到约 **164–180 MB** `[U]`。
  4. **c4 是单批**，所以 golden = `[0,n)` 升序前 K、**没有绕尾**（绕尾只在多批出现）⇒ 语义侧比 c2/c8 简单，这点是利好。

### 1.4 Q4 Cube 可用性：本仓到底有没有真机证据？

**结论：有"真芯片能跑 Mmad+Fixpipe"，没有"判题平台的 radius op 里能跑"——两者不能互相顶替。**

| 包/文件 | 台面 | 读到了什么 | 出处 |
|---|---|---|---|
| `v441-mixprobe` | 先 Compile Error、后 **Runtime Error** | 5 个源文件只收 4 个；内联后编过、case 1 崩 | `ops/radius/v441-mixprobe/NOTES.md` `[V]` |
| `v442-mixonly` | **8/8 Pass，prec 全 1** | `KERNEL_TYPE_MIX_AIC_1_2` + `SetBlockDim(20)` + `matmul::clearWorkspace` 桩**合法**；AIC 臂第一句 `return;` | `ops/radius/v442-mixonly/NOTES.md` `[V]` |
| `v444-aiconly` | **Runtime Error** | AIC 臂只做 2 句 `__gm__` 标量 store 也崩 | `ops/radius/v444-aiconly/NOTES.md` `[V]` |
| `v448` / `v449-aicnodef` | **Runtime Error** | DMA+`Mmad`+`Fixpipe<int8>` 全链崩；`v449` 把 AIV 侧探针全删（只跑真实计算）**照样崩** | `ops/radius/v449-aicnodef/NOTES.md` §5 `[V]` |
| **devlab `FixpipeQ8`**（`build/devlab/c2ub/q8_k.cpp`，血缘 `build/devlab/fixpipe/fixpipe_k.cpp`） | `BUILD_RC=0` / `INSTALL_RC=0` / **run rc=0** | **真芯片 910B3 上 `Mmad` 64×64×16 + `Fixpipe<int8_t,QF322B8_PRE>` 真执行**：`distinct_codes=130`、`nonzero=1980/4096` | `build/devlab/C2UB.md` §6.1 `[V]` |

⇒ **判题平台上"任何非空的 AIC 臂"= RE，4/4；真芯片上 Cube 指令集正常，但那是一个独立 op（自带 json），不是半径 op 的 4 文件投递。** 结论收敛为两支：要么 MIX 的 AIC 臂在这个 aclnn op 上压根没被正确调度，要么我们手写的 `TPosition::A1/B1/A2/B2/CO1` 偏移与框架预留冲突（本内核是纯向量核，从没用过 L1/L0，**没有任何先验证据**说这些偏移合法）。

**KERNEL_TYPE 怎么选**：`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)`（`v442` 8/8 Pass 证过 `[V]`）。MIX 税（`v442` vs `v431-pairnb`）`[V]`：c2 **+5.27 µs（+34%）**、c8 **+6.79（+37%）**、c1 +2.13、**c4/c5/c6 ±0.3%**。⇒ c4 本身不被税打，但 c2/c8 两格会拖均分 **约 −0.2~−0.3**。

**若仍要赌，最小可判微基准（阶段 1，本轮**未建**）**：

1. 唯一合法形状：**4 文件**、探针**全部内联进 `radius.cpp`**（`v441` 第一发的教训）、新包 `ops/radius/v577-cube-matmul/`。
2. AIV 臂 = **只调 `KernelRadius::Process()`**（一句探针都不加，照 `v449` 的做法），这样任何 RE 只能归因 AIC 臂。
3. AIC 臂 = `DataCopy(nd2nz)` → `LoadData` → `LoadDataWithTranspose` → `Mmad 64×64×16` → `Fixpipe<int8,QF322B8_PRE>`，**签名逐字抄 `build/devlab/c2ub/q8_k.cpp`（本仓唯一"真机编过且跑过"的那一版）**：`Nd2NzParams`、`LoadData2DParams`、`LoadData2dTransposeParams`、`MmadParams{cmatrixInitVal=true}`、`FixpipeParamsV220{quantPre,deqScalar}`、`TPosition::A1/A2/B2/CO1` 的偏移、`SetFlag/WaitFlag<HardEvent::MTE2_MTE1|MTE1_M|M_FIX>`（**缺 `M→FIX` 边 ⇒ 507015 L0C read/write conflict**）、`matmul::clearWorkspace` 空模板桩。
4. 值工程：`B[k][j] = (k == j%16)` ⇒ `C[i][j] = A[i][j%16]` 精确，AIV 回读 4096 B 比 `0x10101010` 计数 ⇒ Pass/WA/RE 三态可判。
5. 门禁：`_suite_vec.py` **盖不住这一炮**——它只编 `RADIUS_HAVE_VEC` 两列，`shim2dt.h` 里没有 cube 原语，AIC 臂在它的两列里都不会被实例化 ⇒ 29 个用例全绿也可能 AIC 臂根本编不进去。**替代门禁 = `build/research/aicshim/check_probe.py`（抓名/类型/括号/注释）+ 真机 `OUTBIN` 逐字节对拍 + 判题一发（只回答"哪一级崩"，拿不到错误码）**。
6. 兜底：AIC 链任一级崩 ⇒ 回 `AIV_ONLY`（`workspace=0`、零 MIX 税），c4 只剩 `bigcell` 的**候选 1**（删 4/6 个 ordering 原语，语义恒等，@40cyc 均分 +0.322，RE/WA≈0）。

---

## 2. c4 Cube 时间预算表

**实测常数**（全部 `[V]`，出处见括号）：40 AIV / 20 AIC、1.803 GHz（1 µs = 1803 cyc）；HBM 读 **650 GB/s**（`cube3/DESIGN.md:64` `aclrtMemcpy`）；大块写 **400 GB/s**（`speed2/c6.md:76`，20 MB/50.32 µs）；`Gather` **5.0 lane/cyc**（`bigcell` §7，**`GatherMask` 本身从未单独标定**）；`Fixpipe` **15–16 tick/次**、`Mmad 64×64×16` **1.6–2.4 tick/次**（`C2UB.md` §6.2）；标量 `GetValue/SetValue` 7.4–9.4 cyc；c4 现行 `v468` 1342.673 µs 的四段分解：`d²` 链+`CompareScalar`+`GatherMask` 端口地板 **467.5**（其中 `d²` 链 = 11/13.08 ⇒ **393.1**）、写端 **299.9**、ordering 原语 **162.0**、**未归因残差 413.3**（`bigcell` §5）。

### 2.1 账 A：忠实口径（pair 全量 1.495e8，不压缩活跃集）

| # | 阶段 | µs | 依据 | 能与 HBM 重叠？ |
|---|---|---|---|---|
| 1 | **分块构建**（活跃表压实 + Y 重排 + `nd2nz` 装填） | **15**（标量版 300） | 91×650 次/核；向量压紧 ~10 µs，标量 5 ns/次 = 296 µs `[U]` | 否（AIV） |
| 2 | **matmul**（`Mmad 64×64×16`，K 补到 16；共 2280 次/20 AIC） | **20**（5–70） | 1.6–2.4 tick/次 `[V]`，tick↔cyc=11 `[U]` | 是（AIC） |
| 3 | Fixpipe int8 导出（≈36500 次 × 15–16 tick） | **169** | `C2UB.md` §6.2 明算 `[V]`tick/`[U]`cyc | 与 #4 同一笔 |
| 4 | **掩码写 GM**（149.5 MB） | **230**（400 GB/s 则 374） | 650 GB/s `[V]`；写端实测只有 400 `[V]` | 总线 |
| 5 | 掩码读回 AIV（149.5 MB） | **230** | 650 GB/s `[V]` | 总线 |
| 6 | **掩码展开 → first-K**（1.495e8 lane） | **416**（`GatherMask` 7.2 lane/cyc 则 289） | 5.0 lane/cyc 是唯一实测锚 `[U]` | 否（AIV，可与 DMA 流水） |
| 7 | **边界精确复核**（0.2–2.3% 带，命中块整段重跑） | **50–300** | `C2UB.md` §6.4 仿真带 + `d²` 链 393 µs `[U]` | 否（AIV） |
| 8 | **写端**（`m·K`=1.664e6 槽 + 26.62 MB） | **66.6**（DMA@400）/ **299.9**（现行标量） | 纯带宽 41 µs；v468 实测 13 cyc/槽 `[V]` | 总线 |
| 9 | 入口 + MIX 税 + 每块跨核同步（91 轮） | **15 + 30** | 入口 ~15 µs `[V]`；同步 `[U]` | 否 |
| — | **串行相加** | **≈ 1242**（写端取 299.9 则 **≈ 1492**） | | |
| — | **理想重叠下界**（总线 527 / AIV 230+416+50+45=741 / AIC 374） | **≈ 741** | 全 pair、写端走 DMA、导出全藏 | |

**净账式（最干净的一条）**：`1342.7 − 393.1（d² 链被替掉）+ 460（掩码往返）= **1409.6 µs**`——**比现状还慢 67 µs**。把两项与 Cube 无关的修复白送进去（删 ordering −162、写端改 DMA −233）也还有 **1015 µs**，对 666 差 **1.52×**；对应均分增益 **+0.17**（100/(1+ln(1015/99.879)/ln1.5) = 14.88 vs 现 13.50），**过不了 +0.5 门禁**。

### 2.2 账 B：最好情形（活跃集减半 + 严格乒乓；八项未验全部按最好值）

| 项 | µs | 说明 |
|---|---|---|
| 每块 AIC（11 tile × 18 tick ≈ 198 tick） | 1.2/块 | `Mmad` 2 + `Fixpipe` 16 tick `[V]` |
| 每块 AIV（41600 lane / 5 lane/cyc） | 4.6/块 | 唯一实测锚 `[U]` |
| 每块同步 | 0.3/块 | `[U]` |
| **×91 块** | **557** | AIC 与 AIV **不能重叠**（活跃表依赖上一块展开） |
| 入口 + 边界复核 + 写端 DMA | 15 + 50 + 66.6 | |
| **合计** | **≈ 688** | 对 666 **零余量**（差 3%） |

**这 688 里，每一分都压在一个未验数上**：`GatherMask` 必须真跑 5 lane/cyc（从未单独测过）、写端必须真跑 66.6 µs（v382 RE / v383 WA / v384 WA 三发未解，`WRITEEND_CLOSED.md`）、`deqScalar` 必须真生效（`C2UB.md` §6.3 有**红色负信号**：`n=10/14/18` 三档 int8 输出**逐字节相同**）、fp32 必须是真 fp32、AIC 臂必须不 RE、活跃表必须向量压紧（标量版直接 +296 µs）。**任何一项翻面 ⇒ 900–1500 µs。**

### 2.3 三条"看起来能救"其实救不了的路

| 想法 | 为什么不行 |
|---|---|
| 1 bit/pair 导出 | `Fixpipe` 最窄 int8，没有 1 bit 通道；1 B/pair 就是这条路的物理下限 `[V]` 头文件 |
| 结果不落 GM、直接进 UB | c220 的 `L0C→UB` 是空实现（§1.2 第 1 条）`[V]` |
| 让 AIC 自己展开 first-K | AIC 无向量单元、无 UB；两句 `__gm__` 标量 store 就 RE（v444）`[V]` |
| 借 `workspace` 当中转 | MTE 读 workspace = `0x800000` invalid GM（v453/v455/v457）`[V]`；且 +920~1020 µs |
| 只导出 `d²` 不导出 `d²−r²` | 仍需 `deqScalar` 定标；不带标量乘子时 1 LSB 带在 `r²≪1` 时吞掉全部点 |
| 用 fp32 导出换精度 | 8 B/pair × 2 = 1.196 GB ⇒ **1840 µs**（`C2UB.md` §4）`[U]` |

---

## 3. 反证条件（出现就该翻案）

1. **`GatherMask ≥ 7.2 lane/cyc`**（`bigcell` §7 的翻转门槛）⇒ 展开 416 → 289，账 B 从 688 → 560，**才第一次真正低于 666**。测法：devlab 单条 `GatherMask<2048 lane>` 微基准，0 额度。
2. **`GatherMask` 有"只压紧非零字"的快路**（例如按 64-bit 字先 `CompareScalar` 再只对非零字压紧）且实测 ≥ 30 lane/cyc ⇒ 展开 < 70 µs。
3. **c4 的坐标偏移 `C/w ≤ 1`** 且 **Cube 是真 fp32** ⇒ 复核带宽 1.1e-6，第 7 行归零。
4. **写端 DMA 路线修好且 `deqScalar` 生效** ⇒ 第 8 行 66.6、第 3 行 1 B/pair 成立。
5. **判题平台上 AIC 臂能跑**（任一级微基准 Pass）⇒ §4.1 的"跑不起来"解除。
6. 以上 1–5 里同时出现 ≥4 条 ⇒ 重开阶段 1；否则按本判决封存。

---

## 4. 依据文件索引（全部只读）

- `build/research/bigcell/REPORT.md` §1/§4/§5/§7/§10 —— c4 形状、四段分解、pair 数、`Gather` 5.0 lane/cyc、均分敏感度。
- `build/research/c4/REPORT.md` §2.1 —— `P=7.3e4`、每查询 5816 点、ρ=1.10%（真机 `v437/v438` 探针反解）。
- `build/devlab/C2UB.md` §1–§6 —— L0C 只有 GM/L1 出口、无 L0C2UB、`Fixpipe` 15–16 tick/次、`Mmad` 1.6–2.4 tick/次、int8 三态带 0.2–2.3%、**`deqScalar` 红色负信号**、650 GB/s 锚。
- `build/devlab/c2ub/q8_k.cpp` —— **本仓唯一"真机编过且跑过"的 Cube 源码**（`Mmad`/`Fixpipe`/`TPosition` 偏移/`M_FIX` 边）；血缘 `build/devlab/fixpipe/fixpipe_k.cpp`。
- `build/devlab/notes/PORTAL_STATE.md:663-672` —— workspace 可标量读、**MTE 读 = 0x800000 invalid GM**（v453/v455/v457）；920~1020 µs 的出处与"二手转引"备注。
- `build/devlab/notes/WRITE_END.md:239` —— 借输出缓冲的别名风险（未打）。
- `build/devlab/notes/WRITEEND_CLOSED.md` —— 写端四发负例（v372/v382/v383/v384）；"本地双门全绿仍 WA"。
- `ops/radius/v441|v442|v444|v448|v449` 的 `NOTES.md` —— 判题平台 MIX/AIC 臂 5 发结果（Pass 1 / RE 4）。
- `build/research/aicshim/{shim_aic.h,check_probe.py}` —— 唯一的本地 AIC 语法门。
- `ops/radius/LEDGER.md:178` —— 全部既有 kernel 是 AIV_ONLY + 标量，`workspace_bytes = 0`。
