# 46 · 收官 · 我方 fire 全量（1,885 行）与四队 fire host（163/199/216/211 行）

> 读取口径：我方本地 fire `fire_candidate_decode_fusion.cpp` 全文 1,885 行（900+900+885 三次读完）；
> 四队 op_host `fire_candidate_decode_fusion.cpp` 四份全文（xju 163 / ceprei 199 / snnu 216 / whu 211）。
> 屏障实测（grep 计数，2026-11-17）：PIPE_ALL=35、PIPE_V=28、PIPE_MTE3=4，合计 **67**。
> 历史记录"58 处生效屏障（PIPE_ALL 31 + PIPE_V 23 + MTE3 4）"与本次数值差 +9（35-31=4、28-23=5、MTE3 恒 4）——差异来源应为历史口径按"编译后实际生效实例"或当时快照统计，现按源码字面计数如实记录为 67，两条数据并存留档。

---

## 一、实现方式

### 1.1 我方本地 fire 函数清单（逐函数，行号为本文件行号）

| # | 函数 | 行号 | 作用 | 状态（对照 snnu 重写版，14 号） |
|---|---|---|---|---|
| 1 | `Align32u` | L58-60 | 32B 对齐 helper | snnu:67 同名保留 |
| 2 | `Init` | L67-147 | v36 动静解耦按需 InitBuffer：小用例只给标量 4+1 缓冲，大用例给 Gather 全家桶（fp32 L102-121 / fp16 L122-146） | snnu:76 `Init`+`InitScalarBufs/InitVecBufs`（:240/:266）重写，TQue 化 |
| 3 | `Process` | L149-264 | 总分派：fp32 小→`ProcessScalarF32`(L160)，大→BIG 档 NM 守卫(L172-209)；fp16 小→`ProcessScalarBaseline`(L218)，大→F16 Gather(L216-262)；one 缓冲每核一次 Duplicate(L166-169, L225-228) | snnu:114 重写为 `SelectPath()`(:229) + `VecLoop`(:774) |
| 4 | `Log2Const` | L477-479 | 编译期 log2（srcOffset 取证注释 L472-476） | 本地独有 |
| 5 | `FastArithProg` | L491-510 | 低指令数等差表：播种 8 → 倍增 Adds → 按 64 元素块铺 | snnu:529-548 **同源保留**（14 号:37） |
| 6 | `BuildConstTables<N>` | L511-620 | fp32 三张偏移表：offRaw/offPri 段基址+Adds（L539-559），offAos 周期 40 种子+倍增（L587-619） | snnu:550 `BuildTables` 重写：**一张表服务 6 平面**（14 号:35，UB 省 18.7KB） |
| 7 | `BuildConstTablesF16<N>` | L646-719 | fp16 侧同构建表（步长 12 而非 24，L657-658） | snnu 删除：IS_F16 模板统一（snnu:72），无独立 fp16 建表 |
| 8 | `LoadBlockF16` | L720-739 | fp16 raw+priors 双 DataCopyPad | snnu:408 `LoadRaw` / :419 `LoadPriors` TQue 版 |
| 9 | `ProcessGatherF16<N>` | L744-828 | fp16 Gather 调度：8 候选对齐分核（L759-769）、chunk=min(core_rem,batch_rem,N)(L779-782)、双缓冲 LoadBlock 预发（L788-803）、v40 每 3 chunk 一道 MTE3（L819-821） | 被 snnu `VecLoopRun`(:721) 整体取代 |
| 10 | `ComputeGatherF16<N>` | L836-1019 | fp16 全向量：G1→soaHalf(L902-905)、Cast(L925)、σ 合并 6N(L936-940)、几何 2N 合并(L983-1002)、G3(L1007-1010)、Cast RINT(L1013)、写回(L1017) | 被 snnu `VecSyncG12/Sigma/Geo/G3`(:844/:918/:944/:992) 取代 |
| 11 | `LoadBlock` | L1023-1042 | fp32 raw+priors 双 DataCopyPad | 同 8 |
| 12 | `ProcessGather<N>` | L1050-1146 | fp32 Gather 调度，N3-a 建表下移到 LoadBlock 后（L1090-1104，五条安全论证） | 同 9 |
| 13 | `LoadRawOnly` | L1156-1165 | NM 路径只搬 raw | 同 8 |
| 14 | `LoadPriorsOnly` | L1167-1176 | NM 路径只搬 priors | 同 8 |
| 15 | `ProcessGatherNM<N,IS_F16>` | L1178-1264 | A1/A3 n-major 分核 + priors 常驻复用（L1150-1154：priors 冗余 4.59MB/27%）；u0 按 B 切 unit（L1191-1204）、doPriors=(nIdx!=prevNIdx)(L1222)、MTE3 节流按档分派（L1246-1252） | 被 snnu VecLoopPlan 的 slab 优先 unit 排序取代（snnu:636；14 号:60-61） |
| 16 | `ComputeGather<N>` | L1268-1491 | fp32 全向量主体：G1(L1331-1335)、G2 doPriors 守卫(L1338-1343)、σ 6N(L1388-1392)、几何 2N(L1444-1463)、G3(L1480-1484)、写回(L1489) | 同 10 |
| 17 | `ProcessScalarF32` | L1498-1582 | fp32 小档标量：单块直通（L1525-1542）+ 双缓冲流水（L1544-1581） | snnu:1094 同名保留（14 号:85-86"逐字同源"） |
| 18 | `LoadChunkScalarF32` | L1586-1607 | fp32 标量搬运 | snnu:1117 保留 |
| 19 | `ComputeScalarF32` | L1609-1680 | fp32 标量解码：2 倍展开标量循环（L1639-1673），v14 口径 `(2*sx+(gx-0.5))*str`（L1650-1651） | snnu:1152 `ScalarDecodeCore`+:1195 `ComputeScalarF32`（σ 链抽 `SigmaChain`:1141） |
| 20 | `ProcessScalarBaseline` | L1685-1769 | fp16 小档 = 黄金基线 v222 逐字搬移（L1683-1684） | snnnu 合入 IS_F16 模板统一 `ComputeScalar`:1223 |
| 21 | `LoadChunkScalar` | L1771-1794 | fp16 标量搬运 | 同 20 |
| 22 | `ComputeScalar` | L1796-1874 | fp16 标量解码：Cast(L1808)→σ(L1815-1819)→2 倍展开(L1829-1863)→Cast RINT(L1868)→写回(L1873) | 同 20 |
| 23 | kernel 入口 | L1877-1885 | REGISTER_TILING_DEFAULT + GET_TILING_DATA_WITH_STRUCT + Init/Process | snnu:1260 起同构 |

**关键常量（L277-417）**：`GATHER_MAX=264`/`GATHER_MAX_BIG=528`（L277-278，"P1: Bankgroup +8"）；
`BIG_CASE_CAND=131072`（L289）；`GATHER_SEG=3840`（L348）；`FP16_CHUNK=640`（L360）；
`FP32_SCALAR_CAP=512`（L363）；`SMALL_CASE_CAND=1024`（L376）；
`FP16_GATHER_MAX=264`/`FP16_GATHER_MAX_BIG=528`（L387/392）。14 条 static_assert 防线（L394-417）。

### 1.2 四队 fire op_host 分档表（重点：候选数/rows → key → blockDim）

**xju_aodebiao（163 行，极简两函数派）**
- `CheckShapes` L25-32：3 维/末维 6 + 2 维/末维 5；L31 写法 `raw.GetDim(1) < 0 || priors.GetDim(0) < 0 || raw.GetDim(1)==priors.GetDim(0)` —— 负维（动态 shape）直接放行。
- `FillShapeTiling` L34-54：batch=dim0、count=dim1（L45-46）；溢出防线 `count > UINT32_MAX-63`（L47）。
- `FillBlockDim` L56-74：**jobs = batch × ceil(n/64)**（L63）——64 候选一个 job；`blocks = jobs==0?1:min(jobs,coreNumAiv)`（L68）；**32B 守卫：n×5×bytes % 32 ≠ 0 ⇒ blocks=1**（L70-72，输出总字节非 32B 对齐直接退化单核）。
- `TilingFunc` L76-92：key = dtype（L86-87 `ASCENDC_TPL_SEL_PARAM`），`SetBlockDim(tiling->blocks)`（L89），workspace=0（L90）。
- `InferShape` L98-110：输出 = 输入 shape 且 dim2 改 5；OpDef L120-163 双 dtype 签名。

**ceprei_Tnx（199 行，按 N 行切派 —— ⚠️ 文件损坏）**
- 设计意图（注释可读）：`MIN_BLOCK_DIM=8`（L44，900B 系 blockDim=1 有慢启动路径）、`MAX_AIV_CORES=48`（L55）、**按 priors 行数 N 切而非 B×N**（L86-103：rowsPerCore=ceil(N/cores) 从满核收，L95）、tileRows 均匀回分（L108-110，"不增加 MTE 事务却避免极小尾 tile 多付一组 repeat 与屏障"）、blockDim=clamp(max(usedCores,8),availableCores)（L112-113）、key=dtype（L130）、workspace=0（L134）。
- **反面（致命）**：L64-72 函数头被改坏——签名写成 `bool ValidateInputs(gert::TilingContext*, int64_t&, ...)`，吞掉了原 `optiling::TilingFunc` 的函数头；函数体内 L66-69 又声明局部变量遮蔽形参并 L70 自递归调用；而 L195 `AICore().SetTiling(optiling::TilingFunc)` 引用的 `optiling::TilingFunc` 在全文**不存在**。该文件按原样**编译不过**（bool 函数返回 `ge::GRAPH_FAILED` L71、匿名 namespace 未提供 optiling::TilingFunc）。

**snnu_To_the_distant_horizon（216 行，host-kernel 镜像派）**
- `SelectBlockDim` L29-66：四常量与 kernel 逐字镜像——`SMALL_CAND_H=1024`（L37）/`BIG_CAND_H=196608`（L38）/`CHUNK_MID_H=256`（L39）/`CHUNK_BIG_H=560`（L40），L36 注明"事故⑦的教训"。
- 三段逻辑：小档（≤1024）blockDim cap **8**（L42-46）；向量档复刻 kernel 的 gb/upb/ng 三连（L48-64）：`gbWant=(isBig||B<2)?1:2`（L51）、`groupOK = gbWant>=2 && tailC×6×elemBytes%32==0`（L57-58，**dtype 相关对齐门控**，elemBytes fp16=2/fp32=4 L54-56）、`ng=ceil(B/gb)`（L60）、`units64=upb×ng`（L61），**units<blockDim 时缩核**（L62-64）。
- `ExtractBN` L69-81 / `ExtractAndSelDtype` L84-95 / `GetCoreCount` 兜底链 L98-108（Aiv→Core→1）。
- `TilingFunc` L110-155：totalCandidates=B×N（L127）；**ALIGN=8 八候选对齐块**（L133-137），`candsPerCore=blocksPerCore×8`、`candsRemainder=totalBlocks%blockDim` 写 tiling（L147-148）。
- OpDef L194-206：**4 组 dtype 签名**——组合 2/3 为 (fp16 raw, fp16 priors)/(fp32 raw, fp16 priors)，比其余三队多出 fp16 priors 签名。
- blockDim 决策链：totalCandidates ≤1024 → cap 8；否则 256/560 → upb×ng → min(满核, units)。

**whu_hyosungsink（211 行，PATH 状态机派）**
- 形状硬校验（L15-20）：batch∈[1,8]、candidates∈[1,1048576]、末维 6/5、priors 恒 fp32。
- **total = batch×candidates → PATH 四象限**（L30）：≤128 → PATH 0（total≤核数）或 3；≤65536 → PATH 2；否则 PATH 1。
- PATH 2（中档）：cores=min(32, 满核)，tasks=batch×ceil(cand/512)（L33-37）；**满足 tasks>cores 且 ceil(cand/segments)≤576 时升级 PATH 4（分段）**（L38-44）。
- PATH 1（大档）：8 候选组、span=((groups+cores-1)/cores)×8 → span≤768 为 6 否则 7（L60-66）；batch%2==0 且 span∈[528,704] → PATH 8、(704,832] → PATH 19（L67-72）。
- 小用例特判链（L73-93）：total≤128 → PATH 14（cand%4==0）/10/15/24/26；PATH 13→21、PATH 8→18（L94-95）、batch%4==0 → 12→31/21→32（L96-97）、span≤320 → 33（L98-104）。
- **batch==4 专属**（L105-118）：cand%256==0 → PATH 34、cand≥1025 且 %256==1 → PATH 35（fullTileCores= cand/256 ≤ 满核）。
- 2 的幂/2^n-1 特判（L119-126）：PATH 18/19 且 batch%4==0 且 cand 为 2 的幂 → 36~39/40~43（+batch==8 再 +1）。
- 大 batch==1（L133-142）：span≤512 → tile=128（fineTail：cand%128≠0 且 span≤128）否则 512 → PATH 53/52。
- PATH 65/66（L143-149）：batch==4 且 cand>核数×256 且 %256==0，tileCores 按 `CandidateMediumRows`。
- PATH 51→54（L150-153）：fp32 且 cand%16==0 → cores=cand/16；**`SetBlockDim(PATH==54 ? cores×4 : (PATH==51 ? cores×2 : cores))`（L160）**——只有这两档 blockDim 与 cores 脱钩。
- `segments` 存 **log2(cores)**（L155-159：`while((1u<<shift)<cores)++shift`，非 2 的幂存 32 哨兵）；key = **dtype + PATH 双参**（L162 `ASCENDC_TPL_SEL_PARAM(context, DT_RAW_PRED, PATH)`）。

---

## 二、好在哪里

1. **我方 fast 主路径的 chunk 调度与基线同构且永不过界**：`ProcessGather` 的 chunk=min(core_rem, batch_rem, MAX_CHUNK)（L1083-1086/1114-1119），配头部 L24-34 对"恒定满块跨 batch 边界 ⇒ T1/T2 100% 全错"的复盘——错误教训直接写进代码注释，防复发。
2. **索引表 stride 三量恒等用 static_assert 钉死**：`GATHER_MAX_ALLOC>=GATHER_MAX_BIG`、`TABLE_N%8==0`、`BIG_CASE_CAND > SMALL_CASE_CAND` 等 14 条（L394-417）+ 实例档校验（L517-518、L750-752、L1277-1287）——事故⑦"分档两侧不一致"被编译期防线彻底焊死。
3. **srcOffset 单位=字节的取证注释**（L472-476，官方三处独立实证 + half 打靶复算 100% 吻合）：这是 Gather 用对的第一因，也是最容易错的一处，注释里把证据链留全。
4. **N3-a 建表下移与 MTE2 重叠**（L1090-1104）：把 0.46µs 的 V 建表藏进 ~1µs 的 MTE2 搬运后面，且给足五条无交集论证（buffer 无交集/PIPE_ALL 覆盖/chunk0 不依赖表/bufIdx 恒 0）。
5. **v40 屏障节流**（L1126-1139 注释 + L1136-1139）：定位到"每 chunk 一道 PIPE_ALL 把三级流水每块排空一次、双缓冲红利全被抵消"这一真根因，改成每 3 chunk 一道 MTE3——这是 58→67 处屏障里最有价值的那 4 处 MTE3。
6. **FastArithProg 低指令数建表**（L491-510）：CANN ArithProgression 在 count>8 时每 64 元素插一道屏障（L484-489 实读源码 arithprogression_common_impl.h:69-114），本实现 6 条向量指令覆盖 [0,N)，count 非 64 倍数自动回退——snnu 重写版同款保留（14 号:37）。
7. **snnu host 的 host-kernel 常量镜像纪律**（snnu host L36-40 + L48 注明"与 kernel 同口径推算"）：host 的 gb/upb/ng 复刻 kernel VecLoop 的 unit 推算，blockDim 与 kernel 实际 unit 数对齐——不会出现"开了 40 核只有 12 核有活干"。
8. **snnu host 的 units<blockDim 缩核**（snnu host L62-64）：unit 数不足时主动缩 blockDim，避免空转核走一遍启动路径。
9. **ceprei host 的 MIN_BLOCK_DIM=8 兜底**（L42-44）：900B 系 blockDim 过小有更慢启动路径，抬到 8 让空 block 提前 return——零风险改启动开销。
10. **ceprei 的均匀回分 tileRows**（L108-110）：超出 FIRE_MAX_TILE_ROWS 时不切成 [MAX,...,tiny-tail] 而是先定最少 tile 数再均分，避免极小尾 tile 多付一组向量 repeat 与屏障——切 tile 的"形状意识"。
11. **whu 的 32B 对齐守卫思想**（与 xju L70-72 同源）：xju 直接"非对齐→单核"，snnu host L57-58 把对齐门控做成 gb 选择条件（tailC×6×elemBytes%32==0 才允许 gb=2 分组）——snnu 版更优：不是退化，而是换一条不需要对齐的调度。
12. **whu 的 segments 存 log2**（L155-158）：`while((1u<<shift)<cores)++shift`，2 的幂直接把 shift 编进 tiling，kernel 侧移位代替除法；非 2 的幂存 32 当哨兵——数据编码省一次运行时判断。
13. **xju 的溢出防线写法**（L47 `count > UINT32_MAX-63U`）：比朴素的 `batch*n > UINT32_MAX` 更精确，为 ceil(n/64) 的 +63 预留了余量，防御写到了乘法之前。

## 三、不容易想到的

1. **priors 的 n-major 分核省 27% MTE2**（我方 L1150-1154）：大档实测 MTE2 16.77MB 中 priors 冗余 4.59MB（27%）——priors[N,5] 在 batch 维共享，候选区间连续分核会让一个核跨 2 个 batch 重复搬同一份 priors；NM 路径改为按 N 方向切 unit、priors 双缓冲常驻（L1208/1233-1235 仅 nIdx 变化才重搬）。四队中只有 snnu 重写版同思想（slab 优先，14 号:60-61）。
2. **NM 回退守卫是两条不是一条**（我方 L184-185/L202-203）：`B>=2`（有冗余可省）**且** `nUnitsN >= coreNum×5`（单元够分核）——只看 B 会把小 B 大 N 的用例切出碎片 unit。
3. **snnu host 的 dtype 相关对齐门控**（snnu host L54-58）：`tailC×6×elemBytes%32==0` 中 elemBytes 随 dtype 变——同样的 candidates 数，fp32 对齐 fp16 不对齐，gb 选择必须进 host 算。想把 kernel 的分组决策搬到 host，就绕不开把 elemBytes 也传进去。
4. **whu 的"PATH 54 blockDim=cores×4"**（L160）：blockDim 与"数据分多少份"脱钩——4 个 block 协作处理一个数据单元（kernel 侧应有对应协作逻辑）。blockDim 不必恒等于"数据份数"，它可以大于后者表达"每份的并行度"。
5. **xju 的 64 候选 job 粒度**（L63）：jobs=batch×ceil(n/64) 而非直接 batch×n/8——64 是他们 kernel 单次向量处理的单位，blockDim 决策粒度=kernel 一次循环体，不会出现 blockDim 算对但 kernel 内部还要再切一层导致空转。
6. **ceprei 把 tileRows 上限放在共享头文件**（L28-30）：`FIRE_MAX_TILE_ROWS` 由 op_kernel 头文件给出、host 直接 include——Host 换 Kernel A/B 时**不用改 host 代码、没有 ABI 风险**（L17-20 v17 注释）。常量归属权 = 谁使用谁定义，host 只引用。
7. **我方 G2 之后屏障可删的区间论证**（L1344-1354）：G2 写 soa[6N,11N)、Sigmoid 只碰 [0,6N)——两区间首尾相接但**完全不相交**，所以 G2→σ 之间不需要屏障；而 σ 链后那道 PIPE_V 是跨阶段 RAW 必须留（L1368-1370）。"相邻但相接"≠"重叠"，能省一道是一道。
8. **whu 用候选数的数论性质分档**（L119-126）：cand 为 2 的幂（`c&(c-1)==0`）与 cand=2^n-1（`(c-1)&(c-2)==0`）走不同 PATH，batch==8 再 +1——利用尾块形状决定 kernel 能否满 repeat。这是"从 kernel 的取模/尾块行为反推 host 分档"，一般想不到往数论上靠。
9. **xju 负维放行**（L31）：动态 shape 下 `GetDim()` 可返回 -1，校验写成 `dim<0 || ... ==` 让 -1 直接通过——把"合法性检查"和"动态 shape 支持"合在同一条布尔式里，省一层 if。容易误读成 bug，实为有意的宽容校验（但 P1 未见注释背书，存疑）。

## 四、容易想错的

1. **【本版最大反面】注释与值不同步**：L279-289 v33 注释整段写"阈值 131072 → 196608（v32 真机 A/B 证伪 131072）"，但 L289 实际值仍是 `BIG_CASE_CAND = 131072`；L367 注释写"SMALL_CASE_CAND 65536→8192"，L376 实际是 1024（[k1seg] 又改了一次）。**读这份代码的人按注释会得出错误档位结论**——snnu 重写版 BIG_CAND 落定 196608（snnu:208），证明 196608 才是终值，本版数值停在旧值。教训：改常量必须同步改注释，或者注释里写"当前值见代码"。
2. **【四队反面·致命】ceprei host 文件损坏**：L64-72 函数头吞并（详见 1.2）——L70 自递归、L71 bool 返回 graphStatus 枚举、L195 引用不存在的 `optiling::TilingFunc`。这份 host 按原样**编译不过**，说明该队 fire 提交链路上**没有 host 编译闸门**（或者这份是本地损坏快照）。对照 42 号/43 号 host 层文档该队 swiglu 的 host 完好无损——同一队不同算子的提交质量可以差一个数量级。
3. **把 blockDim 当"纯数据划分"**：whu PATH 54 的 cores×4（L160）证明 blockDim 还表达"每份数据的协作并行度"；照抄"blockDim=min(jobs,cores)"会失去这种能力。反面参照：xju 全文只有 min(jobs,cores)（L68），模型最简但也放弃了协作维度。
4. **32B 对齐守卫直接退化单核**：xju L70-72 `n×5×bytes%32≠0 ⇒ blocks=1`——对齐不满足就放弃全部并行。snnu host L57-59 的做法（对齐失败→gb 退 1，调度换道而非并行归零）才是正解；xju 的写法在 n 很大但尾块不对齐时会灾难性单核。
5. **host 分档与 kernel 分档两套常量各自为政**：snnu host L36 注明"必须与 kernel 侧同名常量逐字一致（事故⑦的教训）"——事故⑦的结构性成因就是"同一个分档在源码里写了两遍"（我方 L270-273 复盘）。反面：whu 的 host L27/30/36 等处 256/512/128 魔数与 kernel 的对应关系只能靠人脑对齐，没有共享头文件（ceprei L28-30 的共享头做法才对）。
6. **"屏蔽屏障求稳"反而慢**：我方 L1375-1378 记录的历史教训——"每 chunk 一个全局屏障导致 T9/T10 慢 23%、T11/T12 慢 34.9%"；屏障是性能税，不是安全带。删屏障的合法性只能来自读写集合的逐条核对（L1346-1354、L1468-1475 各给了一份），不能来自"感觉没事"。
7. **one 缓冲填充时机**：v13/v32 把 `Duplicate(one,1.0f,6×N)` 上提到 Process() 每核一次（L163-169），而不是 ComputeGather 每 chunk 一次——填充是纯 V 指令，每 chunk 重填等于白付 N×6 次 Duplicate。容易漏的点是**填的是大档宽度**（GATHER_MAX_ALLOC）让两档共用（L164 注释"按大档一次性填满"）。
8. **fp16 建表步长照抄 fp32**：fp16 的 raw 源是 half，offRaw 步长必须 12 字节而非 24（我方 L221-223、L657-658"用错建表=全列错位"）。snnu 重写版用 IS_F16 模板从根上消灭了两份建表并存的可能——反面教材就是我方必须靠两套函数 + 注释互相提醒。
9. **Gather 单次 count 与表 stride 是两个无关量**：我方 L294-331 用整页注释区分三量职责（stride/UB 容量/发射粒度），GATHER_SEG=3840 独立于 GATHER_MAX——把它们绑死会让"少发几次 Gather"连带放大 UB（v49-A 曾因此 274KB>192KB 爆表，L328-330）。
10. **局部变量遮蔽形参的静默自递归**（ceprei L64-72）：形参 `(int64_t &batch,...)` 与函数体 L66-69 的局部 `int64_t batch=0` 同名——调用者以为传了引用出参，实际函数用的是自己的局部变量并自递归。C++ 对遮蔽零警告，这类损坏在 diff review 里也极难一眼看出。

## 五、收官声明

### 5.1 我方 fire → snnu 重写版的替换清单（本地行号 → 动作 → 依据行号）

依据 = snnu 重写版 kernel（`snnu_To_the_distant_horizon/.../op_kernel/fire_candidate_decode_fusion.cpp`，1,269 行）行号 + 14 号文档行号。14 号:83 结论原文："拿这份替换本地 1886 行旧版（旧版的 800 行 ProcessGather 残留、SMALL_CASE_CAND 运行期阈值、每 unit 2~3 道 PIPE_ALL，全部已被它修掉）"。

| 本地行号 | 内容 | 动作 | 依据 |
|---|---|---|---|
| L3-51 | v49-A 头部注释块 | 重写为 snnu 版头注释 | snnu:1-66；14 号:83 |
| L277-278 | GATHER_MAX=264/GATHER_MAX_BIG=528 | 删，改 CHUNK_MID=256/CHUNK_BIG=560（真机 560→20.12） | snnu:147/:153；14 号:21-23 |
| L279-289 | BIG_CASE_CAND=131072（注释已宣称 196608） | 改 BIG_CAND=196608（终结注释-值漂移） | snnu:208；14 号:22 |
| L290-292 | GATHER_MAX_ALLOC/MAX_CHUNK/TABLE_N | 删，改 ALLOC_MID 等"分配档 ≥ 实例档"结构 | snnu:176；14 号:69 |
| L376 | SMALL_CASE_CAND=1024 | 保留（与 snnu SMALL_CAND 同值） | snnu:207 |
| L149-264 | Process() 双 dtype 双档 NM 守卫分派 | 换 SelectPath() + VecLoop<N> | snnu:229/:774；14 号:10-19 |
| L166-169, L225-228 | one 缓冲每核 Duplicate（6N/4N 宽度） | 换 Prologue 的 `Duplicate(one, 4N)`（V43 FUSE_F 两除合一后 4N 够用） | snnnu:700-719；14 号:40 |
| L491-510 | FastArithProg | 保留（snnu 同源） | snnu:529-548；14 号:37 |
| L511-620 | BuildConstTables（三张表 6N/5N/5N） | 换 BuildTables：一张 N 长表 + srcBaseAddr 标量偏移服务 6 平面，UB 省 18.7KB | snnu:550-633；14 号:35 |
| L646-719 | BuildConstTablesF16 | 删（IS_F16 模板统一，fp16 无独立建表） | snnu:72/:213 |
| L720-739, L1023-1042 | LoadBlockF16/LoadBlock | 换 LoadRaw/LoadPriors（TQue DeQue 版） | snnu:408/:419 |
| L744-828, L1050-1146 | ProcessGatherF16/ProcessGather（双缓冲调度 + v40 节流） | 换 VecLoopPrologue/VecLoopRun（预发→DeQue→VecSync→slab 预发） | snnu:700/:721/:774；14 号:14-17 |
| L836-1019, L1268-1491 | ComputeGatherF16/ComputeGather | 换 VecSyncG12/Sigma/Geo/G3 四段 | snnu:844/:918/:944/:992/:1015；14 号:18 |
| L1150-1176 | NM 注释块 + LoadRawOnly/LoadPriorsOnly | 删（思想并入 VecLoopPlan：unit=slab×ng+bg，slab 优先 ⇒ priors 每 slab 只搬一次） | snnu:636-658；14 号:60-61 |
| L1178-1264 | ProcessGatherNM | 删（同上，"800 行 ProcessGather 残留"的主体） | 14 号:83 |
| L432, L868-875, L1301-1308 | aosRot_ 三缓冲轮转 | 删（TQue 深度扫描替代：outQ 4→6 好、6→7 差，48.35→49.37） | snnu:380-386；14 号:32 |
| L936-939, L1388-1391 | σ 四连（Muls/Exp/Adds/Div，6N） | 保留等价实现；F 合一进 Sigma 段（V43） | snnu:918-942/:848-855；14 号:40 |
| L1444-1449, L983-989 | v14 -0.5 搬 GXY 侧 + doPriors 承重守卫 | 保留等价逻辑（VecSyncGeo 的 doPriors 形参） | snnu:944-990 |
| L1498-1680 | ProcessScalarF32/LoadChunkScalarF32/ComputeScalarF32 | 保留（逐字同源）；σ 链抽 SigmaChain、解码核抽 ScalarDecodeCore | snnu:1094/:1117/:1141/:1152/:1195；14 号:85-86 |
| L1685-1874 | ProcessScalarBaseline/LoadChunkScalar/ComputeScalar（fp16 黄金基线） | 保留小档行为；结构合入 IS_F16 模板统一 ComputeScalar | snnu:1223；14 号:86 |
| L35×35 + V28 + MTE3×4 | 67 处屏障（grep 实测） | 建表段削到 2 道跨流水屏障；跨"块自己的 MTE2 事件"改 TQue；PIPE_ALL 排空 rawQ 预取代价 ~3.9µs/18% | snnu:562-570/:387-391；14 号:33/:36/:75 |

**替换后预期收益**（14 号:32 实测背书）：分数 48.35 → 49.37；中档建表省 10%+ 屏障白付（14 号:36）。
**本地独有、替换时务必带回的思想清单**（防"换代码丢教训"）：srcOffset 单位=字节取证链（L472-476）、v40 MTE3 节流根因注释（L1126-1139）、NM 双守卫判据（L184-185）、事故⑦ 14 条 static_assert 防线（L394-417）。

### 5.2 四队 fire host 分档横向对比表

| 维度 | xju_aodebiao（163 行） | ceprei_Tnx（199 行） | snnu（216 行） | whu_hyosungsink（211 行） |
|---|---|---|---|---|
| 分档自变量 | jobs=batch×ceil(n/64)（L63） | rowsPerCore=ceil(N/cores)（L95） | totalCandidates 三段（≤1024/<196608/≥196608，L37-49） | total 四象限 + batch/cand 数论特判（L30-153） |
| 档位数 | 1（无档） | 1（N 方向均分） | 3（小 cap8 / 256 / 560） | ≥20 个 PATH（0-66 实际使用） |
| blockDim 公式 | min(jobs, aiv)；非 32B 对齐→1（L68/L70-72） | clamp(max(usedCores,8), aiv)（L112-113） | min(满核, upb×ng)；小档 cap8（L62-64/L44） | 逐 PATH 重算；PATH54=cores×4、PATH51=cores×2（L160） |
| tiling key | dtype（L87） | dtype（L130） | dtype（L93） | dtype+PATH 双参（L162） |
| 对齐守卫 | 输出总字节 %32 → 单核（L70-72） | 刻意不对齐（L99-100 字节寻址） | tailC×6×elemBytes%32 决定 gb（L57-58） | 隐含在各 PATH 的 tile/256、span 区间里 |
| 与 kernel 的耦合 | 弱（64=kernel 向量单位） | 共享头 FIRE_MAX_TILE_ROWS（L28-30） | **四常量逐字镜像 + 注释背书**（L36-40） | 魔数 256/512/128 散布，靠人脑对齐 |
| fp16 priors 支持 | 无（priors 恒 fp32 签名 L140） | 无（L186-188） | **有（4 组签名 L194-206）** | 无（L201 校验 priors 恒 fp32） |
| workspace | 0（L90） | 0（L134） | 0（L152） | 0（L163） |
| 反面 | 非对齐→单核一刀切（L70-72）；负维放行无注释背书（L31） | **文件损坏编译不过**（L64-72 函数头吞并/L70 自递归/L195 引用缺失） | blockDim 决策要与 kernel 严格同步，改 kernel 忘改 host 即隐性错档（靠 L36 注释人肉维持） | 特判过拟合赛题形状（batch==4/cand%256==1/2^n-1 专属 PATH，L105-126），换形状分布即失效 |
| 收官评级 | 极简可抄，守卫偏粗暴 | 设计最好（N 切分+共享头），实现已损坏 | **host 榜**：host-kernel 镜像纪律+dtype 门控 | 特判之王，工程不可维护 |

**四队共同点**（收官确认）：① workspace 全 0——fire 全程片上，host 侧无落地需求；② key 第一参恒为 dtype；③ 全部用 `ASCENDC_TPL_SEL_PARAM` 选模板实例（xju L87/ceprei L130/snnu L93/whu L162，whu 多传 PATH）；④ 全部只 AddConfig("ascend910b")。

**收官总结**：我方 fire kernel 的分档哲学（候选数三段式 + dtype 模板 + NM 双守卫）与 snnu host 的"host-kernel 常量镜像"是同一枚硬币的两面；替换清单（5.1）落地后，本文件 1,885 行收敛到 1,269 行，屏障 67 → 建表段 2 道 + TQue 语义化同步，本地独有的 4 条"思想遗产"（srcOffset 取证/MTE3 节流根因/NM 双守卫/static_assert 防线）随注释一并迁入 snnu 版对应位置。四队 host 的可抄项：snnu 的四常量镜像与 dtype 对齐门控、ceprei 的共享头常量归属与 MIN_BLOCK_DIM、xju 的溢出防线写法、whu 的 log2 编码——不可抄项：xju 的非对齐单核退化、whu 的数论特判森林、ceprei 的（已损坏）裸提交。
