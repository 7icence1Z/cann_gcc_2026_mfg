# redund — 滚动笔记（cells 臂 O(m·nc) 冗余：可消除性研究）

代号 `redund`。任务：判断 `RadiusQueryCells`（`ops/radius/v940-c2vec/op_kernel/radius.cpp` L1738–L1767）
里 `RadiusCellRows` 每 cell 全扫 m 条查询的 O(m·nc) 冗余，能否在
workspace=0 / UB 余量 ~8 KB / 40 AIV / 扫描序契约 下消除。

## 状态

- [x] 读 `build/cb01/root/ARCH_FINDING_1126.md`（主素材）
- [x] 读 radius.cpp L1738–1767（cells 臂本体；实读 L1738–1777）
- [x] 读 radius.cpp L960–976（UB 布局）+ L1422–1456（RadiusCellUB）
- [x] 读 `RadiusCellRows` / `RadiusCellGroup` / `RadiusCellExact` / `RadiusCellLoad` 单函数窗口
- [x] 读派发 L1780–1867 + `qs0/qs1` 出处（kernel L2097–2098：`m*bid/bn`）+ host L120–160（bn 规则）
- [x] 核 m ≈ 25757（FACTS.md §61 L5140–5229；仪器计数口径，不是纯反解）
- [x] 独立重做 root §5 末尾"查询块外层"的算术 ⇒ **否掉**（见下 §5）
- [x] 落地 `VERDICT.md` + `REBUTTAL.md`

## 关键约束（抄一遍，防走神）

1. `workspace_bytes == 0`（无 GM 暂存）。
2. 4 文件 / <390 KB / 禁 PRINTF·getenv。
3. UB 总 192 KB，峰值格已用 184 256 B ⇒ 自由 ≈ 8 KB —— **对 cells 臂这个数不对，见 §2**。
4. 契约：输出按扫描序（点下标递增）取前 K 命中，未命中 `(-1,-1)`。
5. 40 AIV（c4/c5 用满）。

## 纪律

- radius.cpp 只按行号窗口读单函数，每次 ≤90 行，绝不通读。
- 任何时间/收益数字必须标 `[UNVERIFIED]`（预期值 + 依据 + 反证条件）。
- 不提交平台；不改 ops/radius 既有包；不 git 写操作。

## 时间线

- 07:40 建目录，开写笔记。（本文件即"第一个动作"）
- 08:1x 侦察完：主素材 + 6 个代码窗口 + FACTS §61 + 兄弟研究 `cellsrow/VERDICT.md`。
- 08:3x 复核出 root 两处账错（§1、§2）；派发与 blockDim 链核清（§3）。
- 08:5x 定版：§4 的两档方案 + §5 的"物理下限"证明骨架，写 VERDICT/REBUTTAL。
- 09:0x 补 A+ 档（算术分桶，8.1%）—— 超过 A 档，成为首选；`Cast(f32→s32)` 全量风险需探针。
  三份交付落盘：`NOTES.md` / `VERDICT.md` / `REBUTTAL.md`（CR=0，ctl=0）。**收工。**

---

## §1 事实底座（都已逐条核过，可引用）

| 项 | 值 | 出处 / 状态 |
|---|---|---|
| c4 形状 | `m=25 757`、`n∈[16384,24576)`、`k=64`、D=2、fp32 | FACTS §61 + 形状普查（fp16/D3 行） |
| c4 判题拓扑 | `blockDim=40` | host L148–152（`wide_axis`）+ AGENTS §4(b) |
| c4 格数 | `nc=80`（`n<=32768` 分支） | kernel L1689 附近 `nc=(a.n>32768)?40:80` |
| **每核格数** | **2**（`nc/bn = 80/40`） | 派发 L2097–2098 + L1750 `ticket=cell*a.m/nc` 跳过 ⇒ 每核窗口 `m/40=644` 条查询恰好含 2 个 ticket |
| c5 | `nc=40`、bn=40 ⇒ **每核 1 格** ⇒ 本条线对 c5 **收益 0** | 同上 + n∈[57344,65536) |
| 每核 Rows slab 数 | 2 格 × `ceil(m/2048)=13` = **26** | slab=2048 |
| 每核 Group slab 数 | 2 格 × `ceil(n/2048)=10` = **20** | 同上 |
| 全局聚合 slab 数 | 40 × 26 = **1 040** ⇒ root 的 "80×" | — |
| cells 臂 UB 峰值 | 182 272 B，对 196 608 ⇒ **自由 14 336 B**（不是 8 KB） | `RadiusCellUB` L1455 static_assert `170*1024+6144+512*4 <= 192512` |
| 单价 | 2048-lane 块访问 1317；vop 73；Gather 1.19/el（2048 车道 = 2 437）；UB 标量 7.4；GM 标量读 73；屏障 1.04 | OPLAW §2 / AGENTS §0.7.5 |
| c4 单价换算 | 585 µs × 1.8 GHz × 40 核 / 25 757 = **1 635 cycle/查询** | 与 FACTS §61 的 1 639.7 一致 |

## §2 两处必须改的账（REBUTTAL 的骨架，细节见 REBUTTAL.md）

1. **每 slab 的命中行价 2 412 是错的**（root §3 与 FACTS §61.3 同一行）：
   每 cell 每 slab 属于本格的查询 ≈ `m/nc = 322` 条，摊到 13 个 slab ⇒ **≈24.8 条/slab**，
   每条约 2 次 UB 标量访问（`hits.GetValue` + `rows.SetValue`）⇒ `24.8×2×7.4 ≈ 367`，
   不是 `163×2×7.4 = 2 412`。**这个 163 是"每格 322 条"里的 163 被当成了"每 slab"**（又是分母混用）。
   影响：每 slab 价 8 765 → **6 805**；Rows 全价 353.7 → **274.8 cycle/查询 = 16.8% of c4**。
2. **"纯冗余 Load" 记 26 条是错的**：每核必须把 m 条查询**至少看一遍**才能把查询分到格子里（§5 的证明），
   所以 26 条里 13 条**物理必需**，冗余只有后 13 条 ⇒ 126 724 → **63 362 cycle/核 = 6.0% of c4**，
   不是 12.0%。**root 把"每核 2 格"当成了"每核 80 格"。**

顺带核过、root 幸免的一条：`RadiusCellLoad` 里那 16 KB `DataCopy` 确实没计价，但 26 次 × 2048×2×4 B ≈ 416 KB/核，
按 1.5 TB/s ≈ 0.28 µs/核，摊到 1 635 cycle/查询上 < 0.2% ⇒ **不影响结论，可以放过**。

**并且 `static_assert 170*1024+…` 给出的是 182 272 B / 自由 14 336 B**，
又因为 UB 是**相位可复用**的（分类相位 `packed(0..2)`、`dist/term/work` 全空），
"8 KB 余量"根本不是绑定约束 —— 下面两档方案都**不新增任何常驻 UB**。

## §3 派发链（自己核过，因为"每核 2 格"是本次的全部算术基础）

- `bn`：host L148–152 `wide_axis = (n>=8192) || (m*k>=65536)` ⇒ c4 取 `min(AIV核数,m)=40`。
- `qs0 = m*bid/bn`、`qs1 = m*(bid+1)/bn`（kernel L2097–2098）⇒ 每核 644 条查询。
- cells 臂 L1750 `ticket=(int64_t)cell*a.m/nc = cell*321.96` ⇒ `[qs0,qs1)` 宽 643.9 ⇒ **恰好 2 个 ticket**。
- 进臂门（L1815–1818）`bx==1 ∧ by==1 ∧ armWorth`：`armWorth` 只依赖 `a.m/a.n` ⇒ **40 个核同进同出**（这是跨核方案能放屏障的前提）。

## §4 结论两档（VERDICT.md 的摘要）

- **A 档（可落地，低风险）**：把"每格扫一遍 m"改成"每 slab 扫一遍 m、两个格一起收"，即
  `for slab { load 一次; for cell in 我的 2 格 { 掩码 → 行表 } }`。收益 = 13 条冗余 Load =
  **98.4 cycle/查询 = 6.0% of c4**（c4 +0.48 分 ⇒ 均分 **+0.06**）。UB 只需 16 KB（`packed(2)` 在 DD=2/fp32 下恒空），
  语义逐位不变（行表内容与顺序都不变），**写输出之前无任何写入** ⇒ 溢出闸可以安全 bail。
- **B 档（纸面可行，高风险）**：拿 **`out` 当 GM 暂存**做跨核交换（tag 表）：phase1 每核只分类自己的 644 条并写 1 B/查询标签；
  `SyncAll`；phase3 每核读 25 KB 标签表，用 1 次 `CompareScalar(EQ)`+`GatherMask` 组行表；`SyncAll`；再正常写输出。
  收益 **≈13.8%（10~16%）of c4**（c4 +1.19 分 ⇒ 均分 **+0.15**）。代价：2 次 `SyncAll`（有真机先例，见 §6）、
  GM 可见性（需 `DataCacheCleanAndInvalid`）、标签必须是 cuts 的**精确**二值化（只敢走等距 cuts 快路）、
  **本地五门完全没有 `SyncAll`/DCCI 的 shim 实现 ⇒ 本机无法验证**（`build/research/2dtile/shim2dt.h` 里只有 `FPGATE_LAND/FLUSH` 两个补丁）。
- **A+ 档（推荐优先于 A，VERDICT §2.6）**：同一外层翻转 + **算术分桶**（等距 cuts 下 `Cast(floor((x-lo)/step))`，
  12 条 vop 代掉 26 轮 × (4 个 `CompareScalar` + 32 字 SWAR)）⇒ 省 **88 842 cycle/核 = 8.1% of c4**（均分 +0.08）。
  关键语义保险：**输出与查询怎么分格无关**（重分桶不变性，VERDICT §2.4）⇒ 分桶只要"恰好一次 + 升序"就够，
  不要求逐位复现 cuts。唯一门：`Cast(f32→s32, CAST_FLOOR)` 在本包只有 3 次/run 的真机先例（L1585），`v371` 曾是 RE。
- **两档都不值得单发**（+0.06 / +0.15 均分，离 +0.5 发炮判据差 3~8 倍）；B 档只在与别的 c4 机制打包、且先跑一发探针时才谈。

## §5 独立重做 root §5 末尾"查询块外层"的算术 ⇒ **净负，否掉**

root 的三个想法里第 3 条是"把外层换成查询块"，我按自己的分母重算：

- 查询块外层（core 领 query 块，为每个块扫全部点找候选）**不是**"少扫一遍"，而是把
  **候选点集从"格"放大到"查询块"**：查询块的空间范围 = 该核 644 条查询的包络盒，比单个格宽
  `cells/core = 2` 倍以上 ⇒ `used`（候选点数）从 1 320 涨到 2 640~4 000 ⇒ **越过 `u.packet=2048`** ⇒
  `RadiusCellExact` 的每查询 7 条 op 链按 flush 次数线性翻倍（`used>=packet` 就 Exact 一次）。
- 而 Exact 是 **每查询 × 7 op**（`RadiusCellExact` L1531–1547 的链在 `for q<nq` 里面），
  不是"每块一次" ⇒ 候选翻倍 = Exact 翻倍。FACTS §61.5 的 `nc=40` 判负是同一件事的另一面（`used` 溢出 packet）。
- 所以查询块外层：省 `Rows 26-13=13` 条 Load（+6.0%）但赔 Exact 一倍（按 FACTS §61.1 `块③ 511` ⇒ **−15% 级**）⇒ **净负，且负得比收益大一个量级**。
  **root 的"净负"结论方向对，但它没写出原因；原因不是"多扫",是"候选集放大 ⇒ 每查询 op 链翻倍"。**

## §6 跨核可行性的既有手法（这是 B 档唯一的实证依据，不是我的发明）

- `refs/others/code/op_kernel/linalg_pinv.cpp` L219–231（真实提交过的算子）：
  `DataCacheCleanAndInvalid<float, CacheLine::SINGLE_CACHE_LINE, DcciDst::CACHELINE_OUT>(flags[...])`
  → `flags.GetValue(...)` → `{ TPipe continuation_barrier; AscendC::SyncAll<false>(); continuation_barrier.Destroy(); }`
  ⇒ **GM 写→`SyncAll`→DCCI→读** 的完整手法在平台上是通的，且 `SyncAll` 要包在 `TPipe` 生命周期里。
- `build/research/eigh-distill/extract/xdInternet/.../linalg_eigh_base_s3.h` L79：
  `DataCopy(gm_ws[...], ub_comm, 8u); PipeAll(); SyncAll<true>();` ⇒ AIV-only 同步（`<true>`）+ `PipeAll` 收尾。
- 但这两处都**带着真 workspace**；我们 workspace=0 ⇒ 只能写 `out`。而 `out` 最后一格会被自己的写回覆盖
  （`RadiusCellExact` 的命中槽 + 尾部 `-1` 填满 `[0,k)` 全部 k 槽）⇒ **覆盖性可以证明**。
- ⚠️ `SyncAll` 的代价**没有任何本仓读数**（`v836` 量的是 `PipeBarrier`，0.08；不是 `SyncAll`）；
  我按 5 000 cycle/次 记（占 c4 0.4%），**这一项是 B 档最脆的假设**。

## §7 未决 / 下一手（留给后来人，别再猜）

1. `m=25 757` 与 `h=37.40` 都是仪器口径（`Σnh/m`），**没复测过**；B 档的收益对它敏感度低（都是 m 线性），可接受。
2. A 档的容量闸：`u.rows` 只有 8 192 槽，**现状单格超过 8 192 就会写穿到 `ys`（既有隐患）**；
   A 档把它拆成 2×8 192 后仍要加 `found > cap ⇒ bail`。判题数据均匀（格内 ≈322 条，`4096` 是 200σ 外），风险低但**不是零**。
3. B 档必须先打一发**探针**：只做"写 26 880 B 标签到 out 末尾 + `SyncAll` + DCCI + 读回校验 + `SyncAll`"，
   对外层语义零改动，量 `SyncAll` 代价与可见性。**探针不过，B 档整档作废**（编号段 v1580–v1599，先 `dir ops\radius`）。
