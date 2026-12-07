# s2-api —— radius 内核 API 取证清单（只读盘点）

**任务**：给 `radius` 内核作者一份「哪些 API 在本仓真出现过、逐字签名是什么、在什么 dtype 上、有没有在真机上跑过」
的清单，并回答两个定向问题（非 64 倍数 count、带步长的 ramp）。
**方法**：只用 `read` / `grep` / `Select-String` 读仓内文本。**本文件是本次唯一新增文件；没有编译、没有跑任何内核、没有改 `ops/`、没有 git。**
下文所有「设备证据」都是**转抄**自 `build/shotlog.tsv` 与 `build/devlab/notes/**`，不是本次测出来的。

## 0. 证据分级（全文只用这五级）

| 级 | 含义 | 判据来源 |
|---|---|---|
| **T1** | 判题平台 **8/8 Pass** | `build/shotlog.tsv`：`Pass prec=1` × 8 格，带 `sid` |
| **T2** | 判题平台 **Runtime Error / Wrong Answer / Compile Error** | 同上，带 `sid` |
| **T3** | **真机**（devlab 910B3，CANN 9.2.1）单算子跑过、逐元素 verify | `build/devlab/notes/*.md` 的读表 |
| **T4** | **本地仿真**（`build/_suite_vec.py`、`shim2dt.h`）—— **不是设备证据** | 只证语义 |
| **T5** | **外来代码**（`refs/**`、`build/research/eigh-distill/**`）—— **我们从未执行过它** | 只是"别人这么写过" |

⚠️ 两个常见误读，先钉死：
1. `build/_suite_vec.py` / `build/research/2dtile/shim2dt.h` 里的 `Gather/GatherMask/CompareScalar/...` 是**自写 shim**，**T4**。
2. 「8/8 Pass」**不等于**「这条语句被执行过」——只说明含有该语句的包里没有格失败。

## 1. 判决速览（先读这六条）

1. **`Gather` / `GatherMask` 是本仓唯一被真机反复证过的"表消费者"**：v599（`sid 6b02e96c85ad43bbe001fda0`，8/8 Pass）
   L1221-1223 / L1269-1270，v326（`sid 6aff25b185ad43bbe0d6b3b8`，8/8 Pass）L602-604，v344（8/8 Pass）L1373。
2. **int32 `CreateVecIndex` + int32 `Muls` 造"字节偏移表"在真机上跑通过，而且不止一次**：
   v326:563-567（T1）、v613（`sid 6b03bbeb85ad43bbe098ce90`，2026-11-23 12:07，8/8 Pass）L570-572/L762-764（T1）。
   ⇒ 「API 有毒」不成立；**有毒的是 `RadiusGridScan` 的造表位置**（7 发 T2 全在那儿，见 §5）。
3. **同一个"向量造表"动作在门控臂上真机净收益 ≈ 0**：v613 把门控臂 1024 次标量 `SetValue` 换成 2 条向量指令，
   `c1 9.885 → 9.847 µs（−0.038）`，均分 29.19 → **28.79（−0.40）**
   （`ops/radius/v613-armvec/NOTES.md` §5）。⇒ **「8.4 ns/项」这个单价对门控臂不成立**。
4. **去交织（AoS→SoA）能不用表**：`DataCopyPad` 以 `blockLen=4 / srcStride=(DD-1)*4` 取列，v599:1190-1197 **真机 8/8 Pass**；
   但真机实测**慢 2.5–3.5×**（v380-notab，`build/devlab/notes/TABLE_CLOSED.md`）⇒ 语义可用、性能否掉。
5. **`TransDataTo5HD` 全仓 4 处，全在外来 eigh 代码里**（T5），我们是零执行；`TransData`（其它变体）**0 处**。
6. **本仓不存在"一次调用写很多项"的标量批量 API**：`InitConstValue` **0 处**（= none found in repo）；
   唯一一次多写的是 `SetValue` 写 **64 位**（一次落 2 个 int32 项），v599:1125，T1。

## 2. 主表

`dtype` 列只标**本仓真实调用点上**出现的类型。`免向量?` 列 = 「能不能不用向量指令、在 L1119-1129 那个位置造出 `ix[e]=e*(DD*4)` 或完成去交织」。

| API | 逐字签名（一处调用点） | citation | int32/uint32 出现? | 设备证据 | 免向量? |
|---|---|---|---|---|---|
| `DataCopy` GM→UB 平坦 | `DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);` | `ops/radius/v599-bdms20/op_kernel/radius.cpp:1213` | 本处 float；整型版见 T5 `pinv` | **T1** 8/8（v599） | 表若在 GM 可一次搬入；但**核内无合法 GM 常表源**（`v430-intab/NOTES.md` §2① 判否） |
| `DataCopy` UB→UB 平坦 | `DataCopy(d,a,n);` | `refs/others/code/op_kernel/pinv_dsl_common.h:16` | float | **T5** | `ops/` **1171 处 `DataCopy` 全是 GM↔UB，UB→UB 零处** |
| `DataCopy` UB→UB **带步长**（`DataCopyParams`） | `DataCopy(d,a,DataCopyParams{uint16_t(rows),uint16_t(width/8),uint16_t(sourceGap/8),uint16_t(destinationGap/8)});` | `refs/others/code/op_kernel/pinv_dsl_common.h:17` | float | **T5**（全仓唯一一处 UB→UB 步长搬运） | **不能**：三个长度字段单位是 **32 B DataBlock**，表达不了 4 B/8 B 步长 |
| `DataCopyPad` GM→UB 4 B 块（取列/去交织） | `DataCopyPad(c0, gx[(uint32_t)(nbase*DD)+0u], cpp, ppp);`，`cpp.blockCount=nvu; blockLen=4; srcStride=(DD-1)*4; dstStride=0` | `radius.cpp:1190-1197`（参数构造 L1190-1194） | float | **T1** 8/8（v599）；另有同形自检 L1075-1082 | **能**，但真机 **0.29–0.81×**（`TABLE_CLOSED.md`）⇒ 否 |
| `DataCopyPad` UB→GM | `DataCopyPad(gw0[sbase + f], v0, cp);` | `radius.cpp:1320-1321` | **int64** | **T1**（v599 攒批写；v372/v464 同形） | 无关（写端） |
| `DataCopyPad` UB→UB | — | **全仓 0 处**（每个 `DataCopyPad` 调用点必有一侧是 `GlobalTensor`） | — | — | — |
| `TransDataTo5HD` | `TransDataTo5HD<float>(destination,source,params);` + `TransDataTo5HDParams params{false,false,uint8_t(Stride()/16),2,uint16_t(pitch*2)};` | `build/research/eigh-distill/extract/jnu_op-zxfj/eigh/op_kernel/linalg_eigh.cpp:1902`（params :1894；另一处 :1975/:1967） | float | **T5** | 它是 16×16 分块转置，**产不出 0,8,16… 的等差表** |
| `TransData`（其它变体） | — | **0 处** | — | — | — |
| `Gather` | `Gather(c0, raw, ix, 0u, nvu);` | `radius.cpp:1221`（v326:602 / v613:617 / v344:1624 同形） | `ix` = `LocalTensor<uint32_t>`，值是**字节**偏移 | **T1** 8/8（v599、v326、v613、v344） | 消费表，不造表 |
| `GatherMask` | `GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true, nvu, {1,1,0,0}, selv);` | `radius.cpp:1269-1270`（v344:1373 同形） | src0 int32 视图 | **T1** 8/8（v599 / v358 / v344） | 消费表，不造表 |
| `Gatherb` | — | **0 处代码**；语料里只有官方 doc（`s1-refs.md` §2 第 9 行：偏移单位 = **32 B DataBlock**） | — | 无 | **不能**（32 B 粒度对 4/8 B 步长无用） |
| `Scatter` | `Scatter(outLocal.ReinterpretCast<int32_t>(), tmp2.ReinterpretCast<int32_t>(), tmp_offset1, (uint32_t)progress*8, this->cycles);` | 只在外来语料：`[DS:s5s6] …/Argsort_zip/op_kernel/argsort.cpp:431`（见 `s1-refs.md` §3.7） | int32（T5） | **零执行**（T5）；`ops/` 0 处 | 写回用，不造表 |
| `ScatterMask` | — | **0 处** | — | — | — |
| `Interleave` | — | **0 处**。`Interleave(` 全仓仅 1 处 = **torch host 代码** `build/solhunt/raw/opsgnn_radius_host.cpp:708`；`build/devlab/idxrig/idxrig_k.cpp` 的 4 处是**注释** | — | 非 kernel | — |
| `Deinterleave` | — | **0 处** | — | — | — |
| `Brcb` | `Brcb(d,a,uint8_t(n/8),BrcbRepeatParams{uint8_t(pitch/8),uint8_t(pitch)});` | `refs/others/code/op_kernel/pinv_dsl_common.h:39`；int32 形态 `Brcb(d.ReinterpretCast<int32_t>(),a.ReinterpretCast<int32_t>(),uint8_t(n/8),BrcbRepeatParams{1,8});` :52 | **有 int32** | **T5** | **不能**：它把 8 元素块复制到各 repeat，**不是等差** |
| `PairReduce` | — | **0 处** | — | — | — |
| `BlockReduce` / `BlockReduceSum` | `BlockReduceSum<float,false>(pcrLeft[rb*width],prod[rb*8*Stride()+first*8],int32_t((Stride()-first)/8),64,1,1,8);` | `…/jnu_op-zxfj/eigh/op_kernel/linalg_eigh.cpp:127` | float | **T5**；`ops/` 0 处 | 规约，不造表 |
| `WholeReduceMax` | `WholeReduceMax(gg, tt, m64, (int32_t)VEC_REP, 1, 1, 8);`（`m64` = `uint64_t` 车道掩码） | `ops/radius/v326-vecgate/op_kernel/radius.cpp:632`（v344:642 同形） | mask 是 `uint64_t` | **T1** 8/8（v326 / v344） | 规约，不造表 |
| `WholeReduceSum` | `WholeReduceSum(red, prod, r8, 1, 1, 1, 8);` | `refs/others/code/op_kernel/pinv_compact.h:44` | float | **T5**；`ops/` **0 处活调用**（`v336-norecheck/…/radius.cpp:711,713` 只是注释提到） | 规约，不造表 |
| `CreateVecIndex` | `CreateVecIndex(off32, int32_t(0), (int32_t)VEC_CH);` | `ops/radius/v326-vecgate/op_kernel/radius.cpp:564`（v613:570/762 同形） | **int32，真机执行过** | **T1** 8/8（v326、v613）；同时 v374/v610/v430 里 T2 RE | 是**常数步长 1 的 ramp**，可用（见 §5） |
| `ArithProgression` | `ArithProgression(ixi, (int32_t)0, (int32_t)(DD * 4), (int32_t)NB);` | `ops/radius/v371-ixarith/op_kernel/radius.cpp:1081` | int32 | **T2** RE（第 160 炮）；真机只在 **stride=1** 上逐元素 PASS（`RE_TABLE_PROLOGUE.md` §3 S1，`ArithProgression(ixs,(int32_t)0,(int32_t)1,ntab)`） | **唯一自带 stride 参数的 ramp**（见 §5） |
| `Muls`（int32） | `Muls(off32, off32, (int32_t)(DD * 4), (int32_t)VEC_CH);` | `…v326-vecgate…radius.cpp:566` | **int32，真机执行过** | **T1** 8/8（v326、v613）；T2 见 v365:1061 / v430:1131 | **是造 ramp 的唯一真机成功路径**（配 `CreateVecIndex`） |
| `Adds`（int32） | `Adds(d.ReinterpretCast<int32_t>(),a.ReinterpretCast<int32_t>(),int32_t(bias),n);` | `pinv_dsl_common.h:2734` | **int32** | **T5** | 常数加，不能起 ramp |
| `Add`（int32 + `BinaryRepeatParams`） | `Add(d.ReinterpretCast<int32_t>(),a.ReinterpretCast<int32_t>(),b.ReinterpretCast<int32_t>(),uint64_t(width),uint8_t(rows),BinaryRepeatParams{1,0,1,uint8_t(width/8),1,0});` | `pinv_dsl_common.h:53` | **int32** | **T5** | 能造"索引矩阵"（src1 重复步长 0 ⇒ 每 repeat 广播同一行），但要先有两个 ramp 源 |
| `Mul` | `Mul(d2, d2, d2, al);` | `radius.cpp:1241` | **无 int32 调用点**（全仓 `Mul` 都是 float/half） | **T1**（float） | — |
| `Cast` | float→float：`Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD));` `radius.cpp:1211`；float→int32：`Cast(d.ReinterpretCast<int32_t>(),a,RoundMode::CAST_RINT,n)` `pinv_dsl_half_pipeline.h:28` | 同左 | **没有 int32→int32 / int32→int64 的 CANN `Cast` 调用点**；v580:1218-1220 的 `inline void Cast(LocalTensor<int64_t> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count)` 是**手写逐项 `SetValue` 助手**，不是 API | 前者 **T1**；后者 **T5** | 不能当 ramp 用 |
| `Duplicate` | `Duplicate(c0, GRID_FAR, (uint32_t)NB);` | `radius.cpp:1217-1219` | float 处 **T1** | int32 处 **T3**（devlab `Duplicate(ixs,(int32_t)0,ntab)`，`RE_TABLE_PROLOGUE.md` §3 S1） | 铺常数，不能起 ramp |
| `Select` | `Select(a,selected,w,tmp,SELMODE::VSEL_TENSOR_TENSOR_MODE,n);` | `…/jnu_op-zxfj/eigh/…/linalg_eigh.cpp:1982` | float（`ops/` 0 处） | **T5** | — |
| `CompareScalar` | `CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);` | `radius.cpp:1250` | **无 int32 调用点** | **T1** 8/8（v599；v344:1360 同形） | — |
| `ShiftLeft` / `ShiftRight` | `ShiftLeft(h,h,uint32_t(16),k);` `linalg_eigh.cpp:1653`；`ShiftRight<uint32_t,false>(negative.ReinterpretCast<uint32_t>(),p.ReinterpretCast<uint32_t>(),31u,lanes,uint8_t(repeats),UnaryRepeatParams{1,1,8,8});` :689 | 同左 | `ShiftRight` 有 **uint32** | **T5**（`ops/` 0 处） | 位操作，不是 ramp |
| `SetValue` / `GetValue`（标量） | `ix64.SetValue(e >> 1, (int64_t)((hi << 32) \| lo));` + `if (e < ntab) { ix.SetValue(e, e * st); }` | `radius.cpp:1120-1127` | int64 视图写 2 项 / int32 写 1 项 | **T1** 8/8（这就是基线） | **能，而且就是现状**（见 §4） |
| `InitConstValue` / `InitOutput` / memset 类 | — | `InitConstValue` **0 处**（none found in repo）；`InitOutput` 1 处且只在外部驱动 `build/refhunt/_driving/kernels__op_kernel__radius.cpp` | — | — | **不存在批量常数填充的标量 API** |

## 3. int32 / uint32 专列（"在整型上出现过"与"在整型上跑过"是两件事）

| API 在 int32/uint32 上 | 调用点 | 那一发结果 |
|---|---|---|
| `CreateVecIndex` int32 | `v326:564`、`v613:570/762` | **8/8 Pass** |
| int32 `Muls` | `v326:566`、`v613:572/764` | **8/8 Pass** |
| `CreateVecIndex` int32（造 `ntab` 长的表，在 `RadiusGridScan`） | `v374:1097`、`v430:1128`、`v610:1127` | **RE ×3** |
| int32 `Muls`（同上位置） | `v365:1061`、`v430:1131`、`v466`（`radius.cpp:945` 段） | **RE ×3** |
| int32 `ArithProgression`（同上位置） | `v371:1081` | **RE** |
| `Cast` 中转 int32（`Cast(tt,ixs,CAST_NONE,NB)`→`Muls`→`Cast(ixi,tt,CAST_RINT,NB)`） | `v369:1083-1085` | **RE** |
| int32 `Adds` / `Add` / `Brcb` / `ShiftRight` | 只在 T5 外来代码（`pinv_dsl_common.h:2734/53/52`、`linalg_eigh.cpp:689`） | 我们零执行 |
| `Mul` / `Select` / `CompareScalar` 的 int32 形态 | **全仓找不到调用点** | — |

## 4. 问题一：非 64 倍数的 count 有没有活调用？64 对齐这条规矩在实践里是真的吗？

**分的三层说，别混。**

**(a) `CompareScalar`：全仓 3774 处文本调用点，没有一处传非 64 倍数。**
各形态：`al`（= `((valid+63)/64)*64`，`radius.cpp:1186`）、`alr`、`aw`（`((cw8+63)/64)*64`，`v377-x0cut:1194`）、
`rale`（`pnseg*128`，`v379-c3pack:963`）、`lanesAligned`（`v386-dotprefix:1157`，其中 `prefix=128`）、`64u`。
⇒ **这条规矩在本仓是"从未被违反"，不是"被验证过"**：`radius.cpp:1186` 的注释 `// CompareScalar 要 64 对齐` 是唯一的表述，
官方模板里那句 256 B 对齐也只出现在注释里且**已判为假**（`build/research/gathermask/SPEC.md:141-169`；`AGENTS.md` ⛔ ①）。
**没有任何一发真机读数是用非 64 的 `CompareScalar` 换来的。**

**(b) `Gather` / `GatherMask` / `DataCopy`：count 是数据相关的，从来没做 64 对齐。**
`Gather(c0, raw, ix, 0u, nvu)`（`radius.cpp:1221-1223`）与 `GatherMask(..., true, nvu, ...)`（`1269`）里的
`nvu = valid = min(n-nbase, NB)`（`1184-1185`）**没有做任何向上取整**；
`DataCopy(raw, gx[…], nf8)` 的 `nf8 = ((valid*DD)+7)&~7`（`1201`）只对齐到 **8 个元素 = 32 B**。
含这些调用的 v599 / v326 / v613 / v344 全部 **8/8 Pass**。
⇒ 对这几个 API，**64 对齐在实践中并不存在**（它们只受 32 B 粒度约束）。

**(c) 强例：门控臂的向量长度是编译期常数、且就是 1024/2048（64 的倍数）**——
`VEC_CH=2048`（`v326:522`）/ `1024`（`v613` NOTES §2），`v593` 甚至显式把长度取整：
`const uint32_t nv = (uint32_t)(((ntab + 63u) / 64u) * 64u);`（`v593-tabvec:1137`）。
⇒ 本仓作者**自己选择了 64 对齐**，所以真机上**没有**"非 64 向量长度"的正例也**没有**反例。

**结论**：`CompareScalar` 的 64 对齐是**未被反证的自设纪律**（worth respecting，因为零成本）；
`Gather`/`GatherMask`/`DataCopy` 的 count **实践中就是任意的**，且跑得通。
**没有任何一发**能回答"非 64 的 `CreateVecIndex`/`Muls` 会不会崩"——唯一的近邻证据是 `v593:1137` 主动取整（作者不信）。

## 5. 问题二：除了「`CreateVecIndex` 之后 `Muls`」，有没有天生带步长的 ramp API？

**有，而且分两类：**

**① `ArithProgression<T>(dst, startValue, stride, count)` —— 唯一签名里带 stride 的 ramp。**
- 本仓唯一"带真步长"的调用点：`ArithProgression(ixi, (int32_t)0, (int32_t)(DD * 4), (int32_t)NB);`
  `ops/radius/v371-ixarith/op_kernel/radius.cpp:1081`（`DD*4 ∈ {8,12}`）⇒ **T2 Runtime Error**（第 160 炮）。
- 真机上它**存在且正确**，但只被用在 **stride=1**：`ArithProgression(ixs,(int32_t)0,(int32_t)1,ntab)`，
  ntab 8/64/256/1024/2048 逐元素 PASS（`build/devlab/notes/RE_TABLE_PROLOGUE.md:40-46,74-78`，T3）。
  ⇒ **"stride=8/12 的 ArithProgression 在真机上从未成功过"**（一次 T2、一次只测 stride=1）。
- 外来旁证：别人的点云提交里 **就是** 用非 1 步长活的——
  `ArithProgression(idxI, (int32_t)0, (int32_t)(PLANE_IN * (int64_t)sizeof(Tf)), (int32_t)n);`
  与 `ArithProgression(idxI,(int32_t)0,(int32_t)(PLANE_PR*sizeof(float)),(int32_t)n)`
  （`[DS:elec]` NJPJI `fire_candidate_decode_fusion.cpp:117/142`，见 `s1-refs.md` §3.3）。**T5，我们零执行。**

**② 没有别的"原生 ramp"。** 逐个核过：
- `CreateVecIndex` = 步长恒 1（`v326:564`）⇒ 必须再 `Muls`；
- `Brcb` 是 8 元素块复制（`pinv_dsl_common.h:39/52`），不是等差；
- `TransDataTo5HD` 是 16×16 分块转置（`linalg_eigh.cpp:1894-1902`），不是等差；
- `Gatherb` 偏移粒度 32 B（`s1-refs.md` §2 第 9 行，doc）⇒ 对 4/8 B 步长无用；
- `Duplicate`/`Adds` 只能起常数或常数加（`radius.cpp:1217`、`pinv_dsl_common.h:2734`）；
- `Add(...,BinaryRepeatParams{1,0,1,…})` 能造"索引矩阵"（`pinv_dsl_common.h:53`），但要先有两个 ramp 源，T5；
- UB→UB 的 `DataCopy(DataCopyParams)` 单位是 32 B DataBlock（`pinv_dsl_common.h:17`），**表达不了 4 B 步长**。

**结论（给作者的用法）**：本仓真机证过的"带步长 ramp"只有一种写法 ——
`CreateVecIndex(dst, 0, n)` + `Muls(dst, dst, stride, n)`，**int32 视图**，`n` 取 64 的倍数，
**位置在门控臂（`RadiusVecGateScan`/`RadiusVecGateScanHalf`）内**：v326:563-567（T1）、v613:570-572/762-764（T1）。
`ArithProgression` 的带步长形态**只在别人代码里活着**，我们自己发一次崩一次——想用必须先单独测一发（且不该落在 L1119-1129）。

## 6. 明天就能用的三个（按"证据强度 × 收益"排）

| # | 写法 | 为什么明天能用 | 代价/风险 |
|---|---|---|---|
| 1 | `ix64.SetValue(k, (int64_t)((hi<<32) \| lo))` —— 64 位一次写 **2 个 int32 项** | v599 基线本身，**T1 8/8**（`radius.cpp:1120-1127`）；把每核 `2×ntab` 次标量写降到 `ntab/2`（v419 实测 c3 −12.7%） | 无新 API、无新位置；`ntab` 为奇数时补一次单写 |
| 2 | `DataCopyPad` + `blockLen=4 / srcStride=(DD-1)*4` 直接取列（**完全不建表**） | v599:1190-1197 **T1 8/8**，另有 L1075-1093 逐元素自检 | 真机 **0.29–0.81×**（`TABLE_CLOSED.md`）；UB 基址必须 32 B 对齐（`AGENTS.md` 第 170 炮） |
| 3 | `Gather(c*, raw, ix, 0u/4u/8u, nvu)` + `GatherMask(...,true,nvu,...)` 消费一张字节表 | 四条独立的 **T1 8/8**（v599 / v326 / v613 / v344）；`srcOffset` 是**字节**域 | `ix` 必须是 `uint32` 语义；`nvu` 任意的用法已被真机接受（§4b） |

> 想造表又想避开 L1119-1129：**搬到门控臂**（第 3 条里的 v613 已经把门控臂的造表向量化并 8/8 Pass），
> 但 v613 的读数（c1 −0.038 µs、均分 −0.40）说明**门控臂的造表本来就不贵**，省不出分（`v613-armvec/NOTES.md` §5）。

## 7. 零命中清单（原文 "none found in repo"）

`Gatherb`（0 代码）· `ScatterMask`（0）· `PairReduce`（0）· `Deinterleave`（0）· `Interleave`（0 个 kernel 调用点，1 处 torch host）·
`TransData` 除 `TransDataTo5HD` 外（0）· `BlockReduce` 单独名（0，只有 `BlockReduceSum`）· `InitConstValue`（0）·
`Mul`/`Select`/`CompareScalar` 的 int32 调用点（0）· `ops/` 内的 `DataCopy` UB→UB（0 / 1171）· `ops/` 内的 `WholeReduceSum` 活调用（0，只有注释）。

## 8. 我没有核的（留给别人，别当成"没有"）

- 判题平台每次的**真实 `n`**：本仓没有一台仪器记录过，所以 §4 只能说"count 表达式任意"，不能说"某一格用了奇数 count"。
- `refs/算子库_JSONL数据集/**`（JSONL 语料）：**由 `s1-refs.md` 负责**，本文件只引用它的结论（NJPJI 的 `ArithProgression`、argsort 的 `Scatter`）。
- `build/research/2dtile/shim2dt.h` 的全部实现：**T4**，本文件一次都没当证据用。
