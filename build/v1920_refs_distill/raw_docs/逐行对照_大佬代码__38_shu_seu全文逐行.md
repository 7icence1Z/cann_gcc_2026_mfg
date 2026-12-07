# 38 · shu / seu_fumei · SwiGLU 全文逐行（补全 07 号）

> 读取范围（07 号已读段不重复展开，行号仍标注以便回查）：
> - `shu_op-woyidingyaoyingya/op_kernel/swi_glu.cpp`（1358 行）：1-149、311-1358 全文；150-310 段（EmitScalarRange/GatedRows16/ReduceC4AndGate）见 07 号
> - `shu .../swi_glu_tiling.h`（42 行）+ `tiling_key_swi_glu.h`（28 行）全文
> - `seu_fumei_Q10/op_kernel/swi_glu.cpp`（1689 行）：1-514、626-1689 全文；515-625 段（Case3 手写 Mmad）见 07 号
> - `seu .../swi_glu_tiling.h`（11 行）+ `tiling_key_swi_glu.h`（57 行）全文
>
> 两队定位：无 74-key、无 DSL 生成，**朴素但扎实的工程组织**——9~10 个 tiling key、
> 一个 key 一条手写路径、每条路径都是"全手写 + 全手排"。

---

# 一、实现方式（两队逐个 + 分派树）

## 1.1 shu 分派树（swi_glu.cpp:1345-1358）

```cpp
template<typename DT_INPUT_X,uint32_t VARIANT> __global__ __aicore__ void swi_glu(...) {
REGISTER_TILING_DEFAULT(SwiGluTilingData);
if constexpr(VARIANT==29) { R1Fallback<true>(...); return; }          // :1348 通用标量兜底
if constexpr(VARIANT==2)  { S117C6::RunSingletonSwiGlu(...); }        // :1349 d=1 单元素
if constexpr(VARIANT==3)  { C1SparseInputCast(...); }                 // :1350 d=8 稀疏
if constexpr(VARIANT==5)  { C4SingleWorker(...); }                    // :1351 d=32 单核
if constexpr(VARIANT==8)  { MaskC2RowSplit(...); }                    // :1352 d=64 行×列 8 分
if constexpr(VARIANT==50) { C3NativeHalf128(... workspace,16); }      // :1353 MIX_AIC_1_1
if constexpr(VARIANT==51) { C5MajorPipeline(...); }                   // :1354 MIX_AIC_1_2
if constexpr(VARIANT==52) { B36PackedResident<8192,256,64,64>(...,20); } // :1355 MIX 最大 case
if constexpr(VARIANT==53) { S83C7::Run(...); }                        // :1356 d=26 纯 AIV
if constexpr(VARIANT==55) { OuterProductC8(...); }                    // :1357 d=33 纯 AIV
}
```

tiling_key_swi_glu.h:17-27：dtype 只有 FP16 一档，VARIANT 列表 `{2,3,5,8,29,50,51,52,53,55}`（:19）；
kernel 类型四档：50→MIX_AIC_1_1（:22）、51/52→MIX_AIC_1_2（:25）、53/55→AIV_ONLY 且 55 绑定
`C8OuterTilingData`（:26）、53 绑定 `C7VectorTilingData`（:24），其余 AIV_ONLY 默认 tiling（:23）。

swi_glu_tiling.h：基础 `SwiGluTilingData{m,d,blockDim}`（:18-22）；
`C8OuterTilingData`=base+5 保留字+`va_configs[24]`+`weight_main_mask[144]`+`weight_last_k_indices[80]`+
`bias_indices[80]`+`split_mask_u/v[112]`，`static_assert(sizeof==1600)`（:24-34）；
`C7VectorTilingData`=base+`weight_indices[256]`+`outer_indices[416]`，sizeof==2720（:36-42）。
**即 shu 把 gather/scatter/reduce 的全部索引表由 host 预生成塞进 tiling**，kernel 只消费。

各路径要点：
- **R1Fallback（:112-…，VARIANT 29）**：软件 fp16 全链兜底。`FloatBitsToHalfRne`（:29-60）/
  `HalfBitsToFloat`（:62-78）/`RoundHalf`（:80-84）纯整数位操作复刻 RNE；AIC 直接 return（:117）；
  行按 `(total+blockDim-1)/blockDim` 上取再 32 对齐切块（:131）。文件头注释：`// Frozen from
  archived OJ-passing scalar source`（:86-88）——**兜底来自一份已过 OJ 的标量源码，冻结不动**。
- **VARIANT 2（S117C6, :1055-1102）**：d=1。先 `DataCachePreload` 五个输入预热 cache（:1065-1069），
  再标量 `GetValue` 逐个读（:1074-1083）；**comb90b**：z1/z2 写回 UB，让向量单元算同一个 fp32
  表达式，"two scalar/vector round-trips disappear"（:1084-1086），`SiluGateCounter` 用
  `SetMaskCount()+SetVectorMask<float,MaskMode::COUNTER>(count)`（:1043-1053）。
- **VARIANT 3（C1SparseInputCast, :495-546）**：d=8 稀疏。`dotMask[2]={0x000f000f000f000fULL,0}`
  位掩码选 4 active lane（:530），half 域 `BlockReduceSum`（:534），门控走 `S64C1::Gate`
  native-half Exp/Adds/Reciprocal/Mul（:483-491）。
- **VARIANT 5（C4SingleWorker, :318-373）**：M=1,D=32,Q=32 常量（:321），`static_assert(BYTES<96*1024)`
  （:328）；"Two negative X32 copies let each repeat form two complete dot products"——
  两次负拷贝让每个 repeat 装下两个完整点积（:359-361）。
- **VARIANT 8（MaskC2RowSplit, :415-472）**：P=8 个核按 `n0=(p%4)*Q, row=p/4` 行列二维分（:429-430）；
  `ReduceC2Dots`（:391-413）：`MulAddDst<float,half>` 直接把 half 输入乘进 FP32 累加器（:403），
  `BlockReduceSum` 两级 256→64→32（:406-407），`Cast CAST_RINT` 回 half（:410）；
  分支 `BranchMajor=false` 走 `C2DenseDirectGate`（:461-465）。
- **VARIANT 50（C3NativeHalf128, :671-676）**：AIC `B28Producer`（:578-617）算 U/V 两个 64×64 面板
  `Fixpipe F322F16` 进 workspace，**每个面板一个 CrossCoreSetFlag**（:567,571）；AIV `B28Consumer`
  （:620-669）half 域门控（:648-659）；输出地址 32B 对齐则 `DataCopy` 分块否则 `DataCopyPad`
  （:637,662-666）；`y.SetL2CacheHint(CacheMode::CACHE_MODE_DISABLE)`（:632）。
- **VARIANT 51（C5MajorPipeline, :1339-1343）**：BM=BN=128,D=128（:1270）。Producer 四 tile 手排
  （:1269-1305）：V0 权重先于第二块 X 面板入队（:1281-1283），第一 tile 的 Fixpipe 与第二输入
  面板到达重叠（:1294-1298）。Consumer（:1306-1338）：**bias 一次性取负**（:1317），
  `Sub(u, bh, u)` 反向减（:1323-1324 注释 "Bias was negated once. Exp can read the continuous
  -U plane directly"）。
- **VARIANT 52（B36PackedResident, :1023-1036）**：M=8192,D=256，`workers=20` 硬编码（:1355）；
  group 按 `p>=(group+1)*workers/TN` 二分（:1027-1030）；Producer（:901-955）：W1|W2 拼成一个
  B 面板（:930-931），bias 经 `DataCopy<float,DT_INPUT_X>` half→float 直接落 C2 表（:938），
  `Mmad(...biasC2, mp.cmatrixSource=true, unitFlag=3)`（:883-884）——**bias 进 L0C 初值，不是后加**；
  `B36_WORKER_TILES=26`（:830）；流水中预取下一 pair（:873-878）；Consumer（:971-1021）双 bank
  slab 流水，`slabCopy` 一次搬 validTileCount 块（:1002-1007），`used[bank]` 跟踪复用（:995,1000,1015）。
  Epilogue `B36PackedStream`（:834-855）：行布局 [U64,V64] 成对，Muls 取负用 64 lane、
  Exp/Adds/Div 用 128 lane 两档掩码切换（:845-853）。
- **VARIANT 53（S83C7::Run, :1213-1265）**：21 行×d=26。权重 `Gather`（:1258）、X `Brcb` 广播
  （:1259）；投影用裸 `vmla` 内联汇编展开（`ProjectC7Early` :1124-1159）；`FinishC7Gate`
  （:1161-1199）把 vmla 尾批指令与门控向量指令**交错发射**软件流水；输出 `GatherMask` 按
  `LoadMask`（常量 536813567×4，:1110-1120）打包（`StoreC7Rows` :1201-1211）。
- **VARIANT 55（OuterProductC8, :823-827）**：8 核，`block<7` 拿 11 行、`block==7` 拿 8 行
  （:825-826），共 85 行。`PrepareC8Weights`（:692-722）：`vreducev2` 按位掩码压缩权重（:702-703），
  `scatter_vnchwconv_b16` 直接喂 VA0..VA3 寄存器做转置（:709-719）；`ProjectC8Branches`
  （:725-760）：裸 `vmla` 8 次展开（:737-744），`vreducev2` 双掩码拆 U/V（:756-757）。

## 1.2 seu 分派树（swi_glu.cpp:1656-1689）

```cpp
template<typename DT_INPUT_X,int KERNEL_PATH> __global__ __aicore__ void swi_glu(...) {
REGISTER_TILING_DEFAULT(SwiGluTilingData);
KERNEL_PATH==44 → KernelSwiGluD33Rows           // :1661 纯 AIV, d=33, 85 行
KERNEL_PATH==40 → KernelSwiGluStaticPanelStream  // :1665 MIX, 8192×256
KERNEL_PATH==39 → KernelSwiGluStaticD128         // :1669 MIX, 4096×128
KERNEL_PATH==38 → KernelSwiGluStaticCase3        // :1673 MIX, 512×256
KERNEL_PATH==36 → KernelSwiGluFixedD64Columns    // :1677 AIV, 2 行×64
KERNEL_PATH==35 → KernelSwiGluFixedD13Rows       // :1680 AIV, d=13, 21 行
KERNEL_PATH==32/33/34 → FixedStaticRow<D=1/4/32> // :1683-1687 AIV 单行
}
```

tiling_key_swi_glu.h:6-57：9 个 key `{32,33,34,35,36,38,39,40,44}`（:8），38/39/40→MIX_AIC_1_2
（:37-51），其余 AIV_ONLY。**tiling 结构体是空壳**：`swi_glu_tiling.h:9-12` 只有
`uint64_t reserved`，注释 `swi_glu.cpp:7-8`："Static kernels receive dimensions through template
selection, not tiling loads. Keep one aligned word for framework registration; no kernel reads
this payload."——**全部维度信息编码在 key 里，由模板选择传入**。

各路径要点：
- **FixedStaticRow<D>（:82-313）**：static_assert 限 D∈{1,4,32}（:85）；`PITCH=(D+15)&~15`（:87）；
  `WHOLE_BLOCK_ROW/WHOLE_BLOCK_WEIGHT` 编译期判定能否裸 `DataCopy` 免 pad 描述符（:106-109）；
  `DROP_V_BARRIER`（:113）按探针结论删 PIPE_V 栏栅；`LocalMemAllocator<Hardware::UB>` 分配
  （:141-143）；D==1 走 `ScalarProcess` 全标量（:123-130, 225-245），`ScalarExpApprox` 是
  **区间归约+7 阶泰勒**（:192-220，"|r|<=ln2/2 keeps the degree 7 Taylor term below 5e-9"）；
  投影合并：一次 `Mul(product, weight, x, D, 2*D repeats)` 同时算两投影（:275-286），
  `D==PITCH` 时 `WholeReduceSum` 2*D repeats 一发双收（:298-301）。
- **D64Columns（:316-412）**：8 AIV，`row=core>>2, column=(core&3)<<4`（:346-348）；
  一个 counted `Cast(compute,stage,STAGE_ELEMENTS)` 换掉五次逐平面转换（:368-370）；
  融合 `Silu`（:378）+ 门控乘（:380）。UB 预算 `static_assert(EXPLICIT_UB_BYTES<=32*1024)`（:340）。
- **Case3（:414-675）**：M=512,D=256。`TileSplit` 按 AIC 块数分 32 行对齐 tile（:428-437）；
  Cube 段（515-625，07 号已析）；Vector 段（:630-672）：每 lane 只等自己面板的
  `CrossCoreWaitFlag<2>(READY/READY_SECOND)`（:654），raw 手持面一次 MTE2 突发搬入再由 chunk
  解交错（:657-661）。
- **D128（:677-958）**：4096 行×128。16 AIC×4 任务（:690-695）；bias 走 `BIAS` allocator 的
  C2 位 + `DataCopy<float,DT_INPUT_X>` 半转浮直读（:825-832, 771-777）；`mm.unitFlag=3u`+
  `fix.unitFlag=3u` 成对（:864,874），注释 :861-863："One Mmad completes this whole tile, so 0b11
  also marks the last producer the paired Fixpipe waits for"；**每任务一个 flag**：
  `READY_BASE=4`，`CrossCoreSetFlag(READY_BASE+index)`（:740,876）；AIV 双 slot 流水，
  "the copy of task n+1 overlaps the Vector work of n"（:933-934）；`ComputeOutput` 里
  **复用距离信号**：raw slot 两任务后才被覆盖，`V_MTE2` free 信号按复用距离发（:915-917）。
- **D13Rows（:960-1076）**：7 核×3 行，d=13。Gather 外积：索引表由 `Brcb+Copy+Add` 在 UB 里
  现搭（:1033-1035）；`MulAddDst<float,T>` 13 次 K 步累加，向量掩码
  `valid=(1<<N)-1` 且 `valid|(valid<<HP)` 一次盖 U/V 双段（:1047-1053）；输出
  `GatherMask` 按 `0x00001fff1fff1fff` 图案打包（:1055-1057, 1067-1069）。
- **D33Rows（:1078-1229）**：34 核，`core<34` 前半 `Panel<16,0>` 后半 `Panel<17,16>` 两列带
  （:1089-1094）；**Gather 会扫到 K-padding**："reserve through the final padded row, not merely
  align(N*D). The 16-column band needs 544, not 528 halfs"（:1102-1103, 同款 :980-982）；
  half 域乘积再 `Cast` 上浮（:1196-1199）；N==16 用 compact `WholeReduceSum` 一次出
  [gate16,up16]（:1201-1207）；N==17 用第二套 Gather 索引散收（:1209-1216）。
- **PanelStream（:1231-1652）**：8192×256 最大 case。`T170: 60 full 128-row tasks = exactly
  3 per AIC on the Judge's 20 cores. The remaining 512 rows become sixteen 32-row tail tiles`
  （:1253-1258）；**尾巴优先**：`T171` tail 先排空，其 epilogue 藏进第一个 128 行任务
  （:1363-1365, 1591-1592）；L0B 按 k 半块双缓冲（T156, :1352-1356, 1321-1330）；
  X 预取只等 L1→L0A 读完成不等 Cube（T155, :1444-1455）；首个 X 突发先于权重填充等待发出
  （T115, :1416-1431）；Fixpipe 排空用 pending 描述符延迟到下一单元（:1434-1515）；
  Vector 侧逐 group 排空（T169, :1628-1631），整行 256 列就绪后 4 个连续 8KB 突发出
  （T133, :1641-1646）。bias 半域直建不升浮（T157, :1530-1537）；
  **`T120: the Vector pipe keeps RAW order in hardware (proven by T113)` 在 :1538-1576 重复出现 8 次**——
  门控 6 步链全程不插 barrier。

---

# 二、好在哪里

1. **shu 的"冻结兜底"策略**（:86-88 注释 + :1348）：每个确定性优化路径之外，永远留着一条
   从"已过 OJ 的标量源码"冻结来的 R1Fallback。任何优化路径翻车，评测结果仍有底。
   这是我方完全没做的"保险丝工程"。
2. **seu 的"维度进 key、tiling 空壳"**（swi_glu.cpp:7-8, tiling.h:9-12）：9 个 shape 全部
   静态化，kernel 侧零 tiling 解析、零运行时分支。代价是 shape 必须穷举，收益是每条路径
   都能全量编译期展开（`WHOLE_BLOCK_ROW`/`DROP_V_BARRIER` 这类 constexpr 开关才有生存空间）。
3. **两队都把"g/u 拼宽"做到 Cube 维**：seu `PAIRED_COLUMNS=2*COLUMNS`（:419, :54 07 号），
   W1|W2 拼进同一 B 面板（:469, :752, :930-931, :1294-1295）；shu B36 把 [U64,V64] 行成对
   打包（:891 "One full paired matrix: each GM row is [U64, V64]"，:839）。一次搬运一次
   Mmad 出双投影，与 qunzhongjia/ceprei/xju/cuhksz 五家收敛同一结论。
4. **shu 把索引工程前移到 host**（tiling.h:24-42）：C8 的 `weight_main_mask[144]`/`last_k_indices[80]`/
   `split_mask_u/v[112]`、C7 的 `weight_indices[256]`/`outer_indices[416]` 全部由 host 预生成，
   kernel 只做 `vreducev2`/`Gather`/`GatherMask` 消费（:702, :756, :1258, :1205）。
   **kernel 里不出现任何索引计算循环**，比 seu 在 UB 里现搭索引表（:1033-1035, :1140-1151）
   少一整段启动开销；seu 的好处则是不占 tiling 传输。两种取舍都成立，但 shu 的 host 预生成
   在重复 kernel 调用时更优。
5. **seu 的任务编号实验日志**：T113/T115/T120/T133/T153/T155/T156/T157/T169/T170/T171 散布
   全文（:1253, :1303, :1321, :1352, :1363, :1416, :1444, :1530, :1538, :1591, :1628, :1641），
   每条优化都带编号和一句话结论，**结论可引用、可回滚、可复验**。例如 T120 的
   "Vector pipe keeps RAW order (proven by T113)" 直接支撑了删掉整段 PIPE_V 栏栅。
6. **半精度交接一次到位**：两队大 case 全部 `Fixpipe quantPre=F322F16` 把 FP32 累加器
   直接舍成 half 落 workspace（seu :873, :1402, :1464；shu :558, :890），AIV 侧免一次
   舍入往返（seu :730-731 注释、:1244-1246 注释）。
7. **shu 的输出对齐双路**（:637, :662-666）：`(reinterpret_cast<uint64_t>(gy)&31)==0`
   运行时判定，对齐走分块 `DataCopy`，不对齐走 `DataCopyPad`——一行 if 保住两种地址对齐。

---

# 三、不容易想到的

1. **bias 进 L0C 初值，而非后加**（shu B36 :883-884 `cmatrixSource=true` 配 C2 bias 表；
   :938 用 `DataCopy<float,DT_INPUT_X>` 把 half bias 直接转 float 落 C2）。bias 在 Mmad 内部
   与累加器融合，Fixpipe 一出就是带 bias 的投影——省一次向量 Add，且 FP32 域加法精度更好。
   seu 用的是 `Mmad(c,a,weight,bias,mm)` 第四参 bias（:865）+ BIAS allocator（:825-832），同一思想。
2. **comb90b：标量算完放回 UB 让向量单元重算**（shu :1084-1093）。d=1 时标量链算出 z1/z2
   后，不继续用标量算 gate，而是 `SetValue` 进 UB、`S_V` 同步后调向量版 `SiluGateCounter`。
   注释原文："hold z1 and z2 in UB and let the vector unit evaluate the same fp32 expression;
   two scalar/vector round-trips disappear"。反向用法（向量→标量很常见，标量→向量借 UB 中转）
   很少有人想到。
3. **输入取负的符号抵消**（shu C2DenseDirectGate :382-387）：x 已被取负使 pair=[-U,-V]，
   `Sub(pair,bias)` 后 Exp(-U-b) 与 Div/Mul 的两处负号相消，直接得到正确 SiLU，
   **省掉独立的取负指令**。注释原文："Input negation makes the pair[-U,-V]; the two output
   signs cancel."（:382）。同族技巧还有 C5 consumer 的 bias 预取负 + 反向 Sub（:1317, :1324）。
4. **`vreducev2`/`scatter_vnchwconv_b16` 裸指令 + VA 寄存器编程**（shu :702-719, :756-757）：
   直接 `vld_va_reg(VA0..VA3)` 装载目的/源地址对，`scatter_vnchwconv_b16(VA0,VA2,4,1,16)` 发
   scatter 转置。这是绕开 `GatherMask`/`Brcb` 高层 API 的极限形态，只在掩码转置这种
   高层 API 表达不了的场合值得。
5. **复用距离信号**（seu :915-918）：slot 缓冲要"两任务之后"才被下次 CopyInput 覆盖，
   所以 `V_MTE2` free 信号按复用距离发，而不是按"下一任务"发。注释原文："The raw slot is
   only overwritten two tasks later, so the free signal must follow that reuse distance
   instead of the next-task distance."。多数人按最小保守距离发信号，这里精确到真实复用点。
6. **尾巴优先排空**（seu T171 :1363-1365, :1591-1592）：512 行的 32 行尾巴 tile 先做，
   其 epilogue 藏进第一个 128 行主任务里，而不是排在最后暴露。这种"把最短作业调度到队头"
   的 reorder 思路同样适用于我方任何分块输出。
7. **Gather 会扫到 K-padding**（seu :980-982, :1102-1103）：索引驱动的 Gather 不受掩码限制地
   访问 padding 区，raw 缓冲必须预留到"最后一个 padded 行"而非 `align(N*D)`——
   "The 16-column band needs 544, not 528 halfs"。**Gather 的越界访问面比直觉大一个 K**，
   这是埋在 API 语义里的坑。
8. **COUNTER 掩码模式**（shu :1043-1044 `SetMaskCount()+SetVectorMask<float,MaskMode::COUNTER>(count)`）：
   用元素计数代替 norm 掩码，单元素 case 下免手算掩码位。与 `set_vector_mask(0,0)`（:698）
   的"清零掩码配合裸 vreducev2"一样，都是掩码系统的非常规用法。

---

# 四、容易想错的

1. **以为"half 域 Exp/Div 能省一半带宽"就上**——shu 自己三次留下
   `// C5 packed epilogue: native-half Exp/Div candidate; precision pending.`（:474, :548, :678），
   到交卷都没转正。C1SparseInputCast 用了 native-half Gate（:483-491, :540），那是 d=8
   小 case 被验证过；大 case 的 B28/B36 consumer 全部仍是逐位对齐验证过的形态。
   **"candidate; precision pending"留三次 = 作者自己也没敢判**。
2. **以为 Reciprocal 比 Div 快就能换**——shu :301-302（07 号已引）明确：倒数路线多舍一次，
   fp16 域 1 ulp≈4.9e-4。seu 全文 9 条路径里 `Reciprocal` 只在 C1 型小 case（shu :488）
   出现，其余全部 `Div` 直链。
3. **以为最宽 case 的探针结论能推广**——seu `DROP_V_BARRIER`（:110-113）的推理是
   "the widest fixed row (D == 32) already proved stable without the intra pipe barriers
   on the two narrower rows, so it drops them as well"。D=1/4 的 hazard 模式与 D=32 不同，
   这个推广靠的是三档都探过 + RAW 顺序论证，**不是纯逻辑推演**。照抄结论不照抄探针过程
   就会翻车。
4. **以为 unitFlag=3 是单端开关**——它必须 Mmad 端与 Fixpipe 端**成对**声明
   （seu :864+:874；shu :557-558+:883-890）。seu :1516-1518 留了死锁证据：
   "Balance the last two Mmads' L0B releases: unpaired SetFlags hang the block."——
   配对漏一端就是挂死，而且只在收尾处暴露。
5. **以为空 tiling 是偷懒**——seu 的 tiling 空壳（tiling.h:9-12）配合的代价是
   **分发无兜底**：swi_glu.cpp:1683-1688 的 if constexpr 链没有 else，key 不在 9 个之内
   编译期直接选不出实例。shu 用 VARIANT 29 兜底（:1348）是更稳的结构。
   "静态化"与"兜底"是同一枚硬币的两面，只学一半会翻车。
6. **以为写完主循环就完了**——两队收尾都是"对账"段：seu :1511-1512 `pendingIdx+2<myUnits`
   才补 `FIX_M`、:1516-1518 补平 L0B 释放；shu :950-954 收尾等最后两个 FIX/M 事件再
   `ReleaseEventID`。**流水线的死亡都在 drain 段**，不在主循环。
7. **硬编码硬件参数**——shu `workers=20`（:1355）、B36 `M==8192`/`D==256` static_assert
   （:904, :1026）；seu T170 "on the Judge's 20 cores"（:1253）。换一台 20 核以外的机器
   这些常数全错。可以学结构，不能学常数。
8. **反面：shu 的工程卫生**。全文留下大量死代码与占位注释：`// namespace S23C7Cube`（:680）、
   `// namespace S49C7Gate`（:685）、空 `namespace SwiGluSmallDirect {}`（:687-689）、
   `// namespace S38Cube`（:828）、`template<...bool Dump=false>` 只为一条
   `static_assert(!Dump,...)`（:900, :903）、文件头 15-17 定义过的 ARCH_HALF 宏又在
   :101-109 重定义一遍。加上多语句挤一行（:711-719, :1293-1303），可审查性差；
   这些在"作弊审查"场景下是无谓的风险面。

---

# 五、与我方对照

| 维度 | 我方（snnu, 据 06/07 号） | shu | seu | 结论 |
|---|---|---|---|---|
| Fixpipe | 计数 0，Mmad 后手写 Cast | B28/B36 全用，F322F16 | 全部大 case 用，F322F16+unitFlag | **立即补**：半精度交接白送一次舍入 |
| g/u 拼宽 | v124 后用行块 WRS，未拼宽 | pairh 成对 / [U64,V64] 行 | PAIRED_COLUMNS Cube 维 | 5 队收敛，我方仍未做 |
| Silu 融合指令 | 全程手写 4 条链 | 未用（小 case native-half 手写） | :177, :378, :1061, :1220 大量使用 | seu 实证可用，先仿真对 golden |
| 索引工程 | 无 | host 预生成进 tiling（tiling.h:24-42） | UB 现搭（:1033-1035） | 非整 16 K 的 shape 必须补这一课 |
| 兜底路径 | 无 | VARIANT 29 冻结标量源（:1348） | 无（key 穷举） | 学 shu 的保险丝，不学 seu 的裸奔 |
| 优化日志 | 探针散记（v92/v127） | 注释级 disclaimer（:219-227） | T 编号体系（:1253 等） | 学 seu 的编号+结论格式 |
| 事件纪律 | PIPE_ALL 为主 | 定向事件对 + 手排 | 定向事件 + 复用距离信号 | 两队都是"精确到对" |
| barrier 删除 | 保守保留 | 不删 | T113/T120 实证后删 | 删之前必须有本形状探针 |

可立即兑现的三件事：
1. **Fixpipe F322F16 交接**（对标 seu :873 / shu :890）：我方 Mmad 后的 Cast 往返整段可删。
2. **bias 融进 Mmad**（seu :865 第四参 / shu :883 `cmatrixSource`）：省向量 Add 且进 FP32 域。
3. **优化编号日志**：把 v92/v127 的探针结论改写成 T 编号+一句话结论，散记变资产。

必须先验证再上的两件事：
1. 融合 `Silu` 的内部实现域 vs golden 逐点误差（07 号已警告，seu 四处实证但都先仿真）。
2. `DROP_V_BARRIER` 式 barrier 删除：必须复刻 seu 的逐形状探针，不能直接抄结论。
