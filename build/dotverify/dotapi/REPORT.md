# dot 分支 AscendC 骨架 —— 本仓落地静态审计

对象：`origin/dot/radius-algorithms-20261122:handoff/gpt/.../ascendc_patch_skeletons/` 的 `README.zh.md` / `radius_partial_topk.h` / `radius_fused_distance_select.h`（+同目录 4 份路线文档）。**未上真机、未判题**（禁 `build_devlab.py`、禁 `tools/cannjudge.py`）；一切收益 `[UNVERIFIED]`。

## ① 总判

**不能直接落地。** 两文件正文里 **`AscendC::` 调用 0 处、`LocalTensor` 声明 0 处**（唯一 include 是 `radius_partial_topk.h:5` 的 `<cstdint>`；"AscendC/LocalTensor/Sort/Select" 全在注释）⇒ 它们是 host 标量 C++ 伪码（`x_tile[i*DIM+d0]` 直接解引用，无 `DataCopy`/`TPosition`/`PipeBarrier`），连「待编译的设备代码」都不是。更致命的是**算法契约违约**（下表「选择语义」「空槽填充」两行）：题面 L255 明写前 K 取扫描序、**不是**按距离取最近 K，L310 更**明令禁止**按距离排序 —— 把 API 全补齐了也必 Wrong Answer。

## ② 逐 API 判定表

| API / 契约 | 骨架位置 | 判定 | 本仓先例 包名:行号 / 缺什么 |
|---|---|---|---|
| `AscendC::*`（全部） | 两文件正文 | **一处都没有** | 设备侧不可编；骨架=host 伪码 |
| `LocalTensor` / `TPosition` | `partial_topk.h:30` 注释 | 有先例 | `v599-bdms20:1039-1045`（VECCALC UB 槽） |
| `CompareScalar` | 逐轮淘汰方案要用 | 有先例 | `v373-ntab:1161`（8/8）；`v599:1250`；count 须 64 对齐、src/dst 256 B |
| `GatherMask` | 压实取前 K | 有先例 | `v373-ntab:1178`；`v599:1269`（出参 `selv` 是唯一免费计数源） |
| `Gather` | 按下标/字节偏移取分量 | 有先例（有包线） | `v373-ntab:1129-1131`；偏移上限 24564 B ⇒ NB≤2048（`v599:935,988`） |
| `Duplicate` | 空槽/投毒填充 | **有先例但位置有罪** | 起点须 32 B 对齐：`v607-emptyvec:1304` RE；`v608-alignfill:1314` 三段式 8/8 |
| `DataCopyPad` GM→UB | `fused:10`「GM->UB copy」 | 有先例 | `v373-ntab:1103-1105` |
| `DataCopyPad` UB→GM | 写 OUTBIN | **有先例但位置有罪** | UB 源基址非 32 B ⇒ `v382-wsink:973` RE（第170炮）；`v608:1351` 8/8 |
| `Cast` fp16→fp32 | 若吃 fp16 | 有先例 | `v373-ntab:1119` |
| `WholeReduceMax` | 逐轮淘汰找最小 | 有先例 | `v608:642`（7 参 `(dst,src,mask,rep,1,1,8)`）；**带下标出参的重载无先例** |
| `Mins` / `Maxs` / `Muls` | clamp / 翻转求最小 | 有先例 | `v608:637-638,1661-1662` |
| `Sort` | `partial_topk.h:30` | **无先例** | 全仓 `ops/radius/v*/op_kernel/radius.cpp` **0 处活调用** ⇒ 按纪律只能先做对照包 |
| `MrgSort` / `Sort32` | README「UB 中确定性 merge」 | **无先例** | 0 处；`PLATFORM_COMPATIBILITY_GATE.zh.md:11-12` 自己写 `unknown` |
| `Select` | `fused:10`「then Select」 | **无先例** | 0 处活调用 |
| `WholeReduceSum`/`CumSum`/`ReduceSum` | kth 阈值/前缀和自然要用 | **无先例** | 0 处活调用 |
| `ArithProgression` | 若照抄造偏移表 | **有先例但位置有罪** | `v371-ixarith:1081` 编得过、第160炮 **RE 8 格无读数** |
| `ReinterpretCast<int32_t>`+int32 `Muls` 造表 | 若照抄 | **已知有毒** | `v365-vtab:1061`，第157炮 RE、整表作废 |
| `MulAddDst` / FMA 进 d2 | 若按 README「vector FMA」做 | **已知有毒** | 全仓 0 处 `MulAddDst`；单次舍入改 d2 末位 ⇒ 必 WA |
| int64 向量 `Gather`/`Cast` 批量取回索引 | 「把 int64 下标取回」类设计 | **不可落地** | 无此原语；本仓索引一律 int32（`v599:1045` uint32 视图、`:1046` int64 只做标量 SetValue） |
| `ignore_same_index` | `fused:18-19` `id==query_id` | 可对齐但**未把住** | 题面 L279 = 全局号；`v599:317`/`:1279` 皆全局号，但 `v599:2074` 注释仍写「批内号剔除」⇒ 接入必须断言 query_id=全局 i |
| **选择语义** | `partial_topk.h:14-22,36-44` 按 `(dist2,index)` 排序 | **语义不符** | 题面 L255「按扫描序保留前 K——**不是**按距离取最近 K」；L310「**禁止**按距离排序或改变扫描序输出契约」 |
| 空槽填充 | `partial_topk.h:35` `{0.0f,-1}` | **语义不符** | 题面 L257/L310：未命中槽必须 `(-1,-1)`，**禁止**填 0 |
| tile 内 >256 命中 | `fused:15,27` `Pair candidates[256]` + `if (kept<256)` | 静默截断 | 无 fallback（NB=2048 tile 可溢出）；`DELTA>0` 时 `winners[CAP]` 还会越界写 `fused:29` 的 `out[K]` |

## ③ 三问

**Q1 ·「tile 内保留 K 个最小」能不能做？** 「保留前 K 个**命中**」能做，且本仓已做：① `Adds/Mul/Add`→`d2`（`v599:1240-1248`）② `CompareScalar(LE,r2)`（`:1250`）③ `GatherMask` 出**升序压实**下标+计数（`:1269-1270`）④ 标量取前 K 早退（`:1275`）= **3 次向量遍历 + 1 次标量扫**，四个原语全是「有先例」。但「保留 K 个**最小**（按距离）」没有 comparator/排序原语可用，最接近的三条都只能用同族原语搭：**(a) F2 桶直方图**（本仓在跑：`ns` 个桶 ⇒ `ns+1` 次遍历，每轮 `CompareScalar(EQ)`+`GatherMask`，见 `v599:1612-1642` 与 `:1684-1697`）；**(b) 阈值二分**（≈log2(NB)=11 轮，每轮 `CompareScalar`+`GatherMask` 取计数）；**(c) 逐轮淘汰**（K 轮，每轮 `Muls(-1)`+`Maxs/Mins`+`WholeReduceMax` 找最小 → `CompareScalar(EQ)`+`GatherMask` 取位置 → 标量 `SetValue` 投毒，`v608:635-645` 同形态）。**(a) 是唯一在 8/8 真机上跑过的**；**(c) 的「取 argmin 下标」这一步本仓只有 7 参 `WholeReduceMax`（无下标出参）⇒ 得再花一轮 `CompareScalar`+`GatherMask`**。而 README 要的「tile 间 merge」需要 `Sort`/`MrgSort`/`Select` = 全无先例 ⇒ **tile-local 可落地、cross-tile merge 不可落地**。

**Q2 ·「取消中间 distance 张量」是不是等价于现状（无操作）？是。** `v599-bdms20:177-192`（标量臂）`d2` 是函数局部 `float`，`:315-316` 直接 `if (d2 <= r2)`；向量臂 `d2` 是 **UB 张量** `LocalTensor<float>(TPosition::VECCALC, oD2)`（声明 `:1006,1039`），`Adds/Mul/Add` **原地**累加（`:1239-1248`）后立刻 `CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al)`（`:1250`）—— 全文件**没有任何一处对 d2 的 `DataCopy`**，即从来没有 distance 张量落 GM/OUTBIN。我们真正的中间态是 UB 里的候选**坐标**平面（`xs0i/xs1i/jidi`，`:1512-1517`）与写端槽缓冲，不是 distance。⇒ 这条「融合」在本仓**≡ 现状**，0 收益；且它只允许做**不改累加次序**的融合（`v599:1239` 注释钉死「与标量 oracle 的累加次序逐位相同」），任何 FMA 化都是 WA。真正独立的第 3 项（K 专用 compare-exchange 网）属于选择问题，见 Q1，与本条无关。

**Q3 · 平台兼容性门 vs 我们踩过的坑：不一致（它漏的才是要命的）。** `PLATFORM_COMPATIBILITY_GATE.zh.md` 只问「API 家族在不在」（`sort32_support`/`mrgsort_support`/`workspace_bytes`/`tie_break_policy`），**完全没有「放哪儿」与「地址形态」这两个维度**，而这正是本项目最贵的学费：① **UB→GM `DataCopyPad` 的 UB 源基址必须 32 B 对齐**（`v382-wsink:973`，第170炮 RE）—— gate 的 `padding_policy` 只讲数据长度对齐，不讲**基址**；② **向量原语 UB 目的基址同样要 32 B 起来**（`v607-emptyvec:1304` 落 8 B 粒度 ⇒ RE；`v608` 三段式 8/8）—— gate 无此项；③ **「造表位置」本身有毒**：同一 API 挪到 `RadiusGridScan` 造表槽位就 case 1 RE（`v365-vtab:1061` int32 `Muls`、`v371-ixarith:1081` `ArithProgression`、`v374-vecidx` `CreateVecIndex` 三发独立）—— gate 假设「API 支持 ⇒ 能用」，缺**调用点**维度；④ **`Gather` 字节偏移有上限 24564 B**（`v599:935,988`，NB>2048 即越包线，`v340` 死于此）—— gate 只提 `workspace_bytes`，不提偏移范围；⑤ **一次 TLE 作废整次提交**、**同字节两发噪声 µs 级 ±3 µs**（`v373b-refire`）—— gate 的「配对中位数」没给仪器分辨率下限。**结论：gate 是「纸面兼容性清单」，不是「上机存活清单」；它列的全是我们从没死在上面过的项。**

## ④ 若要落地，最小对照包（≤3 条）

1. **先改语义，再谈 API**：删除 `Pair` 距离序（`partial_topk.h:14-22`）与 `PartialTopK` 整段，改成「扫描序前 K」——即本仓 `CompareScalar→GatherMask→标量取前 K` 四步（`v599:1240-1279` 原样搬），空槽改 `(-1,-1)`。**语义不先改，后面任何 API 对拍都是给错答案加性能。**
2. **零新 API 的对照包**：一个包，`op_kernel` 里**只**用上表「有先例」那一列的 10 个原语（`Adds/Mul/Add/CompareScalar/GatherMask/Gather/Duplicate/DataCopyPad/Cast/WholeReduceMax`），`NB=2048`、UB 起址恒 32 B、`Duplicate` 起点与长度都落 32 B；先过 `python -B build\_suite_vec.py <包>` 再求一次 devlab `rc=0`。**不含 `Sort/MrgSort/Select/WholeReduceSum/CumSum/ReduceSum/ArithProgression/MulAddDst` 任何一个字。**
3. **`Sort` 族要先单独证明存在**：按 gate 的「首个窄实验」做，但换成隔离 `Sort`/`MrgSort`（不是 `CreateVecIndex`，它已 8/8 证过两次）——单原语、单位置、`[UNVERIFIED]`、失败即回退；证明通过前，`PartialTopK` 的 merge 分支一律 `#if 0`。
