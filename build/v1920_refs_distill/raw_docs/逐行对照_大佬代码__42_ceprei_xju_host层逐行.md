# 42 · ceprei_Tnx 与 xju_aodebiao host 层逐行解读

> 读的对象（实测行数）：
> - ceprei host：`ceprei_Tnx/code/swiglu/op_host/swi_glu.cpp`，**实际 1,631 行**（简报说 2,863 行，以 wc -l 为准）。除 427-667 路由段（03 号已读、本文引用行号经 grep 回核）外全文逐行。
> - xju host：`xju_aodebiao/code/swiglu/op_host/swi_glu.cpp`，**实际 404 行**（简报说 1,865 行）。全文逐行。
>
> 结论先行：**"31 队全按精确 shape 特化"的机制主战场就在 ceprei host**。ceprei 的 host 不是"挑一个 key"的胶水层，而是一台完整的性能模型机：先让 SDK 出一份 cube tiling，再用三个候选替换器 + 十几个特化规则层把任务网格重排到"每个实测过的 shape 家族"各归其位，最后按精确公式规划 workspace。xju host 则是另一种答案：404 行做对"语义解析 + 防御性校验 + 一个 cost 判据"，没有 shape 特化。

---

## 一、实现方式

### 1.1 ceprei host 总体结构（1,631 行 = 五块）

```
swi_glu.cpp (optiling namespace)
├── [28-64]   常量表 + 环境变量开关 + CubeCoreCapScope（RAII 限核）
├── [85-423]  匿名 namespace：cube tiling 生成器 + 3 个候选替换器 + 性能模型
│     ├── GenerateCubeTiling      [85-118]   MultiCoreMatmulTiling 封装
│     ├── ChooseCvTaskShape       [124-154]  CV 任务网格细化
│     ├── ConfigureVectorBuffers  [156-200]  UB 预算 → vecChunkElements
│     ├── PeakTileElements        [206-212]  建模每核峰值 tile 工作量
│     ├── InputTrafficElements    [214-217]  建模输入搬运量
│     ├── GenerateNarrowCubeTiling[219-247]  窄 N 候选生成（带回读校验）
│     ├── TryNarrowCubeTiling     [249-290]  候选替换器 1：拆窄
│     ├── TryLargeCubeTiling      [292-350]  候选替换器 2：并粗
│     └── TryAlignedTiling        [358-423]  候选替换器 3：sN 对齐（v95/v97）
├── [427-1572] TilingFunc（本文核心）
│     ├── [427-667]   精确 shape 特化路由段（03 号已读）
│     │     ├── [500]      SetTilingKey(32U)（一个精确特化出口）
│     │     ├── [509-513]  scalarFeature (n==1) / smallVector 判据
│     │     ├── [569-580]  lean64 判据 → vectorKey = leanEligible?7 : (lean64?8 : (scalarFeature?3 : 1))
│     │     ├── [622-627]  稀有 key 编码进数值：5000+k / 50000+k*16+m / 60000+k*16+m
│     │     └── [630]      SetTilingKey(vectorKey)
│     ├── [668-674]   fallback：GenerateCubeTiling(64,64) + ConfigureVectorBuffers
│     ├── [675-684]   m/n/k 落 tiling；TryNarrow → TryAligned → TryLarge 三连
│     ├── [686-718]   自算 tile 总数定 blockDim；SetTilingKey(4)（自动 cube 主路）
│     ├── [725-889]   任务网格特化层 v127 / v143 / v-tail / v154
│     ├── [904-1015]  v-c5-2 / v173 / v86 / v78 / v-c8t3（各 shape 家族专属网格）
│     ├── [1021-1163] v-rag / v-rag2 / v-kfix3 / r103 / r99 / 通用短K合并
│     ├── [1169-1279] v56 网格 / key5 (1:2) / 全K驻留 / key9 / key31 / L0B 预算 / 两轮任务
│     ├── [1280-1468] key35 / key40 / key43 / key52 / key65 / key66-68 / key185
│     ├── [1471-1551] key189/190：六元代价字典序搜索（通用长K收尾）
│     └── [1552-1571] workspace 精确规划（两个半平面 + 库 workspace + 溢出检查）
├── [1576-1590] InferShape / InferDataType
└── [1593-1631] OpDef（仅 DT_FLOAT16 / ND / ascend910b）
```

### 1.2 ceprei：常量层与实验基础设施 [28-64]

```cpp
// swi_glu.cpp:28-30
constexpr int32_t PREFERRED_BASE_N = 512;
constexpr int32_t ALTERNATE_BASE_N = 256;
constexpr int32_t FALLBACK_BASE_N = 64;
// swi_glu.cpp:41
constexpr uint32_t VEC_BYTES_PER_ELEMENT = 2U * sizeof(float) + 2U * 2U * sizeof(uint16_t); // = 16B
```

- [34] `MIN_VECTOR_LAUNCH_CORES = 8`——"调度下限"与"逻辑归属"分离的注释（31-33）：launch 维度可以人为抬高做 A/B，所有权仍按 usedCoreNum。
- [35] `UB_RESERVED_BYTES = 32KB`：所有 UB 预算计算里先扣的库保留量。
- [45-49] `EnvI()` 环境变量开关，注释明说"判分环境不会设置它们"——`SWGLU_AIC`[67]、`SWGLU_AIV`[76]、`SWGLU_CHUNK`[194] 三个旋钮只在本地 A/B 用。
- [51-64] `thread_local cubeShapeCoreCap` + RAII `CubeCoreCapScope`：允许在某段逻辑里临时把 AIC 数封顶（[66-73] `PlatAic` 读取），不出作用域自动还原。

### 1.3 ceprei：性能模型的三个积木 [206-217, 156-200]

```cpp
// swi_glu.cpp:206-212  每核峰值 tile 元素（16 对齐填充后）
static uint64_t PeakTileElements(...) {
    const uint64_t tiles = CeilDiv(m, cube.singleCoreM) * CeilDiv(n, cube.singleCoreN);
    const uint64_t cores = tiles < aic ? tiles : aic;
    ...
    return CeilDiv(tiles, cores) * CeilDiv(rows, 16U) * 16U * CeilDiv(cols, 16U) * 16U;
}
// swi_glu.cpp:214-217  输入搬运量（不假设 tile 间复用）
return 2ULL * m * k * CeilDiv(n, cube.singleCoreN) + 2ULL * n * k * CeilDiv(m, cube.singleCoreM);
```

UB 预算 [156-200] 是 host 与 kernel 的接口契约：
- [159] bias 占用 = `ceil(n/8)*8 * 2 * sizeof(float)`（两个 fp32 bias 向量）。
- [169-176] `n<=128` 窄 N 形状走"紧预算"：预留 7168 元素 FP16 out stage（[170]）+ 4KB reserve，每元素 16B；其余形状每元素 18B、上限 8192 元素（[186-188]，注释引用实测：4096 cap 时 128x256 tile 的 mte2 4.7us + scalar 3.6us 占 12.7us 墙钟里只有 0.7us 真向量运算）。
- [189] chunk 最终按 16 对齐。

### 1.4 ceprei：三个候选替换器（把 SDK tiling 当"草稿"而非"答案"）

**TryNarrowCubeTiling [249-290]**：当 SDK 网格没吃满核（`oldTiles >= aic` 直接返回，[258-259]），试 sN=64/32 两档窄候选（[264] `widths[2]={64,32}`），接受条件是一组启发式比值（[281-283] 注释自述 "These are heuristics, not profiling"）：活跃核 ≥50% 增加、建模峰值 tile 工作量 ≤25% 增加、建模输入流量 ≤50% 增加。

**TryLargeCubeTiling [292-350]**：m≥4096 且 m*n≥1048576 才进（[294]），把 singleCoreM 翻倍合并任务，前提是至少还有两波任务（[303-304] 注释 "Coarsening is safe for occupancy only if at least two waves exist"），并要求 peak/traffic 双降（[330-331]）。同时[337-349]把 chunk 顶到 8192（"same buffers, only enlarge the DMA batch"）。

**TryAlignedTiling [358-423]**（v95/v97，最精妙的一个）：
- 触发条件极窄：仅当 SDK 给出的 `singleCoreN % 16 != 0`（[369-371]，即 sN=171/86 这类非对齐值）且 `n % baseN == 0`（[366]）。
- [377] 候选 baseM 表 `{128, 64, 48, 32}` × factor 2..16 全搜。
- [395-399] 生成候选后逐字段校验 SDK 真的照单全收（singleCoreM/singleCoreN/baseM/baseN）。
- [409] **v97 关门条款**：`if (candidate.baseK <= baseline.baseK) continue;`——注释引用本机实测（[404-407]）：1024x1024 bK 64→128（K 迭代 16→8）净赚 11.2%；512x1024 没改善 bK 只改 bM，mte1 6.54→9.15（+40%）、整体 +5.4%。结论写在注释里："单纯把 sN 对齐本身没有机制收益，必须附带 bK 改善才划算"。
- [417-422] 最终接受还要求 `bestPerCore <= oldPerCore` 且流量 ≤1.2 倍，任何失败原样返回、零副作用。
- [80-83] 注释给出历史实测：1024x1024 收益约 -11.3%（sM 256→384、sN 171→128、bK 64→128）。

### 1.5 ceprei：TilingFunc 主战场——shape 家族特化规则塔 [668-1572]

**起步（fallback）**：[668-674] 任何路由失败都兜底 `GenerateCubeTiling(64,64)`；[680-684] 依次跑三个 Try*；[718] 自动 cube 路固定 `SetTilingKey(4)`，注释 [716-717]："auto-picked cube route is always the basic-API L1-resident engine (key 4): it beats the MatmulImpl path on every measured shape class"。

**自算 tile 数（旧 bug 的教训写进了注释）**：
```cpp
// swi_glu.cpp:690-692
// 用 tiling 里的 singleCoreM/singleCoreN 自己算 tile 总数，不再依赖 cube.usedCoreNum。
// 旧版直接拿 cube.usedCoreNum 当"实际处理的 tile 数"，一旦它小于 tile 总数，
// 尾部 tile 就既不算 cube 也不做后处理 → 输出残留脏数据（且与精度/分核方式无关）。
```
[709-710] `usedCoreNum = min(totalTiles, aicNum)`；[712-714] blockDim 落 tiling 并 SetBlockDim。

**特化规则塔**（每条都是"条件 → 重排 cvTaskM/N + blockDim → SetBlockDim"，失败即跳过保持原网格）：

| 行号 | 规则 | 触发条件（抄原文） | 动作 |
|---|---|---|---|
| [725-786] | v127 | key4 且 `m*n*k >= 200000000` | 拆 N 再拆 M 到 16 对齐半宽，直到每核 ≥2 轮（解决"每核 1 任务时 AIC/AIV 只能串行"，[720-724]）；k≤512 时钳到 128（[766-773]，"L1-resident bulk path is layout-proven for task extents <=128"） |
| [795-827] | v143 | key4 且 k≤256，tiles<8 | 钳 tN/tM 到 64（[801-806]），v148 追加：仍 <16 再拆 N 到 32（[811-814]），"up to 16 AICs share the wall" |
| [835-873] | v-tail | key4 且 k≤256，tiles≤2 | 65x33/72x36 这类 ragged shape：从 16 起搜第一个 tail-safe 宽度（tail==0 或 ≥16），接受上限 12 任务（[862]） |
| [878-889] | v154 | tiles==16 且 aic≥8 | blockDim 收到 8："16-task grids run two tasks per AIC … the second task's whole fetch hides behind the first"（[875-877]） |
| [904-925] | v-c5-2 | `n<=128 && k<=128 && 3585<=m<=8192` | `tm=(m+47)/48` 平衡到 48 tile（每 AIC 恰 2 个），或 tm3=3*aic 轮；实测 -0.7..-1.0us（[900]）；m=2048 回退所以下限 3585（[901-902]） |
| [931-961] | v173 | `n==128 && k<=128 && 640<=m<=1280` | goal=60% AIC（[933] `goal=(aicNum*3)/5`），tm 受 `vecChunkElements/128` 容量钳制（[932]）——"Derived from runtime resources only" |
| [965-977] | v86 | `n==256 && k==256 && 768<=m<=1536 && cvTaskM>64` | tm 减半到 64，让配对 AIV 能重叠下一 tile（[962-964]） |
| [984-1000] | v78 | k≤512 且 cvTaskM>128 | 16384x256 实测 bulk 31.1 vs slab 44.4us（[981]），把超 128 的 M 任务拉回最大 tail-safe 宽度 ≤128 |
| [1005-1015] | v-c8t3 | k≤64、32≤m≤128、17≤n≤64 | 三份一链 tile，blockDim=3；实测 65x33 -0.23 / 88x33 -1.06 / 96x44 -1.58us（[1004]） |
| [1021-1066] | v-rag / v-rag2 | key4/5、k≤256、tail∈1..15（或 cvTaskN>128） | 向下搜第一个 tail-safe 宽度，M、N 各一关 |
| [1076-1088] | v-kfix3 | key4、`k>64 && k%64!=0 && ((k+63)/64)%2==0 && n>cvTaskN` | **缺陷区守卫**：K 非 64 倍数且拆成偶数个 64 单元时 SDK 寻址 bug 产脏数据（复现于 (6,96)/(6,112)/(96,96)/(65,96)，[1070-1073]）→ 强制 `cvTaskN = min(n,128)` 整列取数，"bit-identical correct for every failing cell"（[1074]） |
| [1095-1116] | r103 | 16 任务家族、176≤n≤256 | 半拆 N 后向上取整到 16 对齐：512x193 -0.51us / 449x208 -0.88us（[1091-1092]） |
| [1121-1128] | r99 | 16 任务、cvTaskN==128 | 与 r97 家族同款"一任务一核"调度，R96 实测 ~0.7..1.0us |
| [1135-1163] | 通用短K合并 | cvTaskM/N 均 16..32 且 tiles==2*blockDim | 先把 N 并到 64 再把 M 并到 64（<4096 元素），核数 ≥4 才接受——注释 [1129] 强调 "no test-case dimensions"（不绑测试维度） |
| [1169-1179] | v56 | k∈[768,1024]、128≤m≤384 | 网格定死 128x64："one 16-aligned row pitch for every key"（[1164]） |
| [1183-1186] | key5 | `m*n≥2097152 且 k≤256`，或 `m*n≥1048576 且 k==1024`，且 cvTask≥8192 | Vector 1:2 拆分路 |
| [1189-1204] | 全K驻留 | k∈[512,1024]、k%64==0、n%64==0、m≥512 | 查 L1 大小（[1191-1195] `512*k <= l1Bytes`），cvTask=128x64，`reserved |= 512` |
| [1206-1211] | key9 | tiny 网格 + `ubSize >= SWIGLU_TINY_RAW_UB_BYTES + 32K` | 极小矩形三核路；但 [893-895] 注释：key9 的 ProcessRoutePipeline 有已知 hang bug（507046）只留极小口 |
| [1213-1235] | key31 | k∈[65,256]、17≤m≤128 | 每核一个 ≤64x64 tile 全 K 分支累加；**现场查 L1/L0A/L0B/L0C 四级容量**（[1219-1227]：l1≥393216、l0a≥ma*128*4、l0b≥64*128*4、l0c≥131072） |
| [1238-1257] | L0B 预算 | k∈[65,256] | branchKBlock=128 只有双缓冲都装得下才 `reserved=128`（+256 位表示 WP 四 B 槽，[1253-1255]） |
| [1261-1279] | 两轮任务 | k==64 && n==64 && 3585≤m≤8192 | tm=ceil(m/2aic)，每元素 14B 实算 UB（[1269-1270] `chunk*14 + bias + 4096 <= ubSize`） |
| [1280-1298] | key35 | k∈[65,1024]、m≤16 | 逐级查 L1（`(128+ma)*kal*2 <= l1`）→ L0A/L0B/L0C → UB，全过才 SetTilingKey(35) |
| [1299-1305] | key40 | m≥1024，k≤256 时 m*n≥1048576 / k>256 时 ≥524288 | 大 M 家族升级 key |
| [1306-1328] | key43 | k∈[65,256]、m≥129 | tn=128、tm 从 64 向下找 tail-safe，容量校验后 SetTilingKey(43) |
| [1329-1359] | key52 | k∈[65,128]、k%16==0、m≥1024 | maxRows 由 L0A/L0C/UB 向量行数三者取 min（[1339-1345]），全 K 驻留一网格 |
| [1361-1377] | 预算位 | m≥512、k∈[512,640] | `reserved |= 1024`（+2048 位表示 bk=128，[1374-1375]） |
| [1378-1404] | key65 | m≥512、k∈[129,256] 且 k%16!=0 | tn=64 分组，`groups = aic/nb`，任务 ≤核数才接受 |
| [1408-1430] | key66/67/68 | m≥1024、k∈[768,1536] 且 k%128==0，cvTaskN%128 余 1..64 | 只换"不满的最后一个 128 列子群"；oldKey==4→66 / 5→67 / 40→68（[1428]），`reserved |= 16777216` |
| [1434-1468] | key185 | k≥512、reserved==0、cvTaskM/N 均 >128 且 cvTaskN%128!=0 | 用 **gcd(available, nb)** 求 band 数让 N128 任务数恰为整数波（[1439-1447]），接受条件：MMAD 命令数下降且 padded area 不升（[1458-1459]） |
| [1471-1551] | key189/190 | k>256、reserved==0、源 key∈{4,5,40} | **六元代价字典序搜索**：cost[6]={area, reads, stores, biasRepeats, totalReads, mmas}（[1520]），mode 0(4096)/mode 1(8192) 两档，tn 16..128 步进 16 全扫，逐元比最优（[1522-1529]）；注释 [1469-1470]："Select a balanced resource-feasible grid, not a sampled shape gate"——这是从"采样特化"向"通用模型"收敛的收官一步 |

**workspace 规划 [1552-1571]**：
```cpp
// swi_glu.cpp:1552-1558
const uint64_t workspacePitch = CeilDiv(tiling->cvTaskN, 16U) * 16U;
const uint64_t matrixElements = CeilDiv(m,cvTaskM) * CeilDiv(n,cvTaskN) * cvTaskM * workspacePitch;
// 与 kernel 侧的 planeElements_ 公式必须逐字一致
const uint64_t alignedPlane = (matrixElements + 1023) / 1024 * 1024;
const uint64_t planeElements = alignedPlane + PLANE_GUARD_ELEMENTS;  // 再加 1024 元素护栏
```
[1564-1566] 两个无偏半平面强制 dot 舍入先于 fp32 bias 相加；[1567-1568] `libWorkspaceBytes > SIZE_MAX - user` 溢出检查；[1570] 总 workspace = 库 workspace + 用户平面。

**路由段的 key 编码法（427-667，grep 回核）**：[500] 精确特化出口 key32；[580] `vectorKey = leanEligible ? 7 : (lean64 ? 8 : (scalarFeature ? 3 : 1))`；[622-627] 把 shape 编码进 key 数值本身——`5000+k`（m==1 且 k∈{32,64}）、`50000+k*16+m`（m≥2 且输出 ≤256）、`60000+k*16+m`（输出 256..512）——即"key 数值即 shape 档案"。[15] 版本头注明 "key 2 always uses AIC-local MatmulImpl + AIV epilogue"。

### 1.6 xju host 总体结构（404 行 = 语义解析 + 校验 + 一个判据）

```
swi_glu.cpp (xju_aodebiao)
├── [26-29]   ToU32Positive（负值/0 归 0）
├── [32-39]   SwiGluInputs 五输入聚合体
├── [41-55]   FetchInputs：抓 shape + dtype，空指针判死
├── [57-69]   ShapeElements：逐维累乘，溢出/负维判死
├── [71-85]   CheckWeights：元素数 == k*n，且 (d0,d1)==(k,n) 或 (n,k)
├── [87-112]  CheckShapes：b1==b2 元素数、k=x 末维、m=前缀积、溢出上限
├── [115-159] 语义解析：GetLastTwoDims / ResolveK / ResolveN（bias 长度优先）
├── [161-176] ResolveTransposed：方阵歧义默认 [N,K]
├── [178-202] ComputeM / ComputeBlockDim（AIV tile：n 按 SWIGLU_OUT_TILE 切）
├── [204-232] FillTilingData（tileM=32, tileN=128, useCube=0）/ PrepareBuffers
├── [235-274] TryEnableCube：cost 判据 + MatmulApiTiling + workspace
├── [276-322] TilingFunc：主线 + ASCENDC_TPL_SEL_PARAM
├── [326-365] InferShape（输出末维 = N，bias 推不出时从 W1 反推）/ InferDataType
└── [369-404] OpDef（仅 DT_FLOAT16 / ND / ascend910b）
```

**防御性校验层**：
```cpp
// swi_glu.cpp:62-63  乘法溢出保护
if (dimension < 0 || dimension > UINT32_MAX ||
    (dimension != 0 && elements > INT64_MAX / static_cast<uint64_t>(dimension))) return false;
// swi_glu.cpp:108  乘积上限
if (k * n > INT64_MAX || m * n > INT64_MAX) return false;
```
[75] 权重元素数必须 `== k*n`；[96] b1/b2 元素数必须相等。

**语义解析——N 和转置从哪来**：
```cpp
// swi_glu.cpp:142-143
// For this five-input SwiGLU, both linear branches produce the same N.
// Bias length is the most reliable source of N and also works for [1, N].
// swi_glu.cpp:161-166
// For square K == N matrices the shape is ambiguous, so prefer [N, K]
// instead of [K, N]. This is essential because transposing a square weight
// changes the result even though its shape is unchanged.
```
[167-176] `ResolveTransposed`：唯一能证明 [K,N] 的才回 0，否则一律 1（[N,K]，Linear 风格）——**方阵默认按 [N,K] 而不是 [K,N]**。

**TryEnableCube 的 cost 判据 [235-274]**：
```cpp
// swi_glu.cpp:240-241
const bool cubeWorthIt = (k >= 16U) && (k > 512U || m > 4U) &&
                         (static_cast<uint64_t>(m) * n >= (4096ULL + k - 1U) / k);
```
注释 [234]："matrix work dominates activation for K >= 16"。判据是三条：K 足够大、要么 K 很长要么 M 不止几行、输出面积 ≥ ceil(4096/k)。此外 [242] 两个权重必须都是 [N,K] 布局才敢开 cube。通过后 [247-262] 用 `MatmulApiTiling`（单核版，注意与 ceprei 的 MultiCoreMatmulTiling 不同）固定 base 32x128（[258] `SetFixSplit(32,128,-1)`），[273] workspace = `m*n*4 + GetLibApiWorkSpaceSize()`（fp32 中转平面 + 库 workspace）。

**TilingFunc 主线 [276-322]**：解 shape（[294-304]）→ FillTilingData（[311]，默认纯 AIV 路 tileM=32/tileN=128）→ TryEnableCube（[312]）→ [314-315] blockDim + SetBlockDim → [316-319]：
```cpp
uint32_t DT_INPUT_X = static_cast<uint32_t>(dtypeInputX);
uint32_t KERNEL_MODE = tiling->useCube ? ASCENDC_TPL_MIX_AIC_1_1 : ASCENDC_TPL_AIV_ONLY;
bool USE_CUBE = tiling->useCube != 0;
ASCENDC_TPL_SEL_PARAM(context, DT_INPUT_X, KERNEL_MODE, USE_CUBE);
```
——我方 host 与这里的差距只在 [240-243] 的 useCube 判据与 [312] 的调用时机；xju 同样没有 shape 维度的 key。

**InferShape 的正确姿势 [326-359]**：输出 = x 形状但**最后一维换成 N**；[344] `n = b1Shape->GetShapeSize()`；[346-356] bias 元数据不可用时从 W1 反推（`d0==k → n=d1`，否则 `d1==k → n=d0`）。

---

## 二、好在哪里

1. **host 是性能模型，不是路由表**（ceprei [206-217, 1490-1537]）：PeakTileElements / InputTrafficElements / 六元代价字典序三套模型都在 host 现算，特化规则接受与否全靠模型对比，而不是"这个 shape 抄这个参数"。尤其 key189/190 [1471-1551] 把此前所有"采样式特化"收敛成一个通用搜索——注释原话 "Select a balanced resource-feasible grid, not a sampled shape gate"。
2. **零副作用纪律**（ceprei [244-246, 409, 417-422, 680-684]）：每个 Try* / 特化层失败路径都原样返回；`GenerateNarrowCubeTiling` 生成候选后逐字段回读校验 SDK 真的接受了请求（SetFixSplit 固不了 K，所以必须自己验 baseK）。任何一层失守都只损失一次优化机会，不损失正确性。
3. **每条特化规则自带实测数字**（ceprei [82, 183-185, 404-407, 900-903, 981, 1004, 1091-1093]）：-11.3%、+5.4%、-0.7..-1.0us、31.1 vs 44.4us、-0.23/-1.06/-1.58……规则不是猜的，是 A/B 出来的，而且注释里连"为什么这条规则的边界在这"都写清了（v-c5-2 从 3585 起，因为 m=2048 回退）。
4. **把 SDK bug 当一等公民防御**（ceprei [893-895, 1067-1088, 737]）：key9 的 507046 hang、K 偶数单元寻址 bug 的 507015、"task tail 1..15 trap Fixpipe/Nd2Nz"——三类已知地雷全部在 host 层用守卫条款拦死，而不是等判分环境撞上。
5. **host/kernel 契约逐字对齐**（ceprei [1555]）："与 kernel 侧的 planeElements_ 公式必须逐字一致"——workspace 大小由 host 用与 kernel 相同的公式现算，1024 元素对齐 + 1024 元素护栏 + 双半平面，溢出显式检查（[1567-1568]）。
6. **实验基础设施与判分安全隔离**（ceprei [45-49, 67, 76, 194]）：所有 A/B 旋钮走环境变量，注释明示判分环境不设——本地随便摇，线上零影响。
7. **xju 的语义解析层做对了最容易错的部分**（[142-176, 344-356]）：N 从 bias 长度取（bias 是唯一同时适配任意 batch 前缀和 [1,N] 权重的来源）、方阵权重默认 [N,K]、InferShape 输出末维换成 N 且有 W1 反推兜底。404 行没有一行浪费。
8. **防御性校验按系统边界做**（xju [57-112]）：host 是外部输入的边界，乘法溢出、负维、b1≠b2、权重形状不匹配全部判死——这正是"只在系统边界校验"的正确位置。

## 三、不容易想到的

1. **把 SDK GetTiling 的输出当草稿而不是答案**（ceprei [680-684]）：拿到 MultiCoreMatmulTiling 结果后还要过三道替换器（拆窄/并粗/对齐）+ 十几个特化层。默认 tiling 只保证"合法"，不保证"好"——"SDK 的 tiles==cores 均衡"在多个家族实测是劣调度。
2. **"每核恰好 1 个任务"是性能陷阱**（ceprei [720-724, 875-877, 962-964]）：tiles==cores 时配对 AIV 与 AIC 只能先后跑、没有跨 tile 流水可叠——所以 v127 拆到每核 ≥2 轮、v154 反向把 16 任务收到 8 核让第二任务的取数藏在第一任务后面、v86 把 tm 减半。三种相反的修法针对同一个病根。
3. **16 尾部规则**（ceprei [737-740, 829-832, 911, 916, 1087 上下文]）：task tail 落在 1..15 会 trap Fixpipe/Nd2Nz（报 507015），所以所有切分必须 `tail==0 || tail>=16`——这个约束决定了几十条规则的形状，包括 v-rag/v-rag2 的"向下搜第一个 tail-safe 宽度"。
4. **对齐本身没有机制收益**（ceprei [402-409] v97）：直觉上 sN 对齐 16 会更快，实测 512x1024 只对齐不改善 bK 反而 mte1 +40%、整体 +5.4%——必须同时减少 K 迭代次数（bK 64→128，1024x1024 净赚 11.2%）才值得动。
5. **key 数值即 shape 档案**（ceprei [622-627]）：`50000 + k*16 + m` 把 (k,m) 编进 key，kernel 侧 switch 直接反解——不需要额外 tiling 字段的"零成本特化通道"，代价是 key 空间要自己管理不冲突。
6. **workspace 的双半平面设计**（ceprei [1564-1566]）：两个无偏半平面是为了让 dot 乘加的舍入发生在 fp32 bias 相加**之前**——workspace 大小不只是"够用"，还承载舍入语义。
7. **方阵权重的转置歧义**（xju [161-176]）：K==N 时形状无法区分 [K,N]/[N,K]，而转置方阵 shape 完全不变、结果却变——必须靠约定（Linear 风格 [N,K]）而非形状推断，且注释里明确写了为什么这是 "essential"。
8. **N 的最可靠来源是 bias 长度**（xju [142-143]）：x 只给 K、权重两维二义（转置），bias 长度是唯一无歧义且对 [1,N] 权重也成立的 N 来源——输入解析顺序本身就是设计决策。

## 四、容易想错的

1. **拿 `cube.usedCoreNum` 当 tile 总数**（ceprei [690-692] 注释自述旧版 bug）：SDK 的 usedCoreNum 可以小于 tile 总数，尾部 tile 就既不算 cube 也不做后处理 → **输出残留脏数据**，而且看起来与精度/分核方式无关，极难排查。必须自己 `CeilDiv(m,sM)*CeilDiv(n,sN)` 现算。
2. **以为 SetFixSplit 能固定 K**（ceprei [244-246]）：SetFixSplit 的 K 传 -1 也可能被 SDK 改掉——生成候选后必须回读 `result.baseK == baseline.baseK` 校验，否则拿到一份"以为固定了其实没固定"的 tiling。
3. **以为 tiles==cores 是最优调度**（ceprei [720-724] v127、[962-964] v86、[1118-1120] r99 的 R96 实测）：多个家族里"一任务一核"实测比"两任务一核"慢 0.5~1.0us——核占满 ≠ 流水叠满。
4. **以为拆得更细总是更好**（ceprei [1016-1020] v-rag 注释、[901-902]）：16 任务网格再拆分实测回退；m=2048 的 48-tile 平衡也回退——所以 v-c5-2 的下限定在 3585。特化规则的边界往往由"反例"划定，不是由"正例"。
5. **以为 InferShape 拷贝 x 形状就行**：ceprei [1582] 直接 `*outputShape = *xShape`——输出末维应是 N（bias 长度）而不是 K，这里等于把 N 的计算责任完全甩给了不校验输出形状的判分环境；xju [343-357] 才是正确写法（末维换 N + W1 反推兜底）。两队同题，一个偷懒一个做全——对照鲜明。
6. **以为窄 N 形状可以套通用 UB 预算**（ceprei [163-176]）：n≤128 的紧预算要单算（perElement 16B、预留 7168 元素 out stage），套 18B/元素的宽预算公式会算出错误 chunk，kernel 侧直接越界。
7. **以为纯 Vector 路不用管权重布局**（xju [242]）：xju 开 cube 的前提之一是两个权重都解析为 [N,K]——如果 host 解析转置的结果和 kernel 假设不一致，非方阵权重直接算错。转置解析必须 host/kernel 一致且对方阵有唯一约定。
8. **以为 workspace 给个库大小就够**（ceprei [1563-1570]）：至少要 `lib + 2*planeElements*2B`，plane 还要 1024 元素对齐 + 1024 护栏；漏掉护栏或对齐在边界 shape 上就是越界写。

## 五、与我方对照

我方 host（swiglu op_host）只有一条 `ASCENDC_TPL_SEL_PARAM` 按 dtype 选 key，无任何 shape 维度。对照两队：

| 维度 | 我方 | xju（404 行） | ceprei（1,631 行） |
|---|---|---|---|
| key 选择 | 仅 dtype（SEL_PARAM） | dtype + KERNEL_MODE(AIV/MIX) + USE_CUBE [316-319] | 路由段精确特化 key（1/3/7/8/32/5000+k/…）+ 自动 cube 主 key4 + 家族 key（5/9/31/35/40/43/52/65/66-68/185/189/190）[580,630,718,1185,1210,1233,1296,1304,1326,1357,1401,1428,1465,1549] |
| shape→参数 | 无 | m/k/n 解析 [294-304]，tileM=32/tileN=128 固定 [213-214] | m/k/n 解析 + cvTaskM/N 网格由性能模型/特化层逐 shape 重排 [686-1551] |
| useCube 判据 | 无 | `k>=16 && (k>512\|\|m>4) && m*n>=ceil(4096/k)` [240-241] | 默认全走 cube（key4），Vector key 只留给小输出 [509-513, 716-717] |
| 输入校验 | 无 | 溢出/负维/权重形状全查 [57-112] | 基本不查（信任判分环境），但把已知 SDK bug 查成守卫条款 [1076-1088] |
| 转置歧义 | 无 | 方阵默认 [N,K] [167-176] | host 不解析转置（权重布局在 kernel 固定），靠 OpDef 只收 fp16 [1596-1620] |
| workspace | 默认 | `m*n*4 + lib` [273] | 双半平面 + 对齐 + 护栏 + 溢出检查 [1552-1571] |
| InferShape | 拷贝 x | 末维换 N + W1 兜底 [343-357] | 拷贝 x [1582]（偷懒项，见四.5） |

**最值得先搬的三件事**：
1. xju 的 **ResolveTransposed + ResolveN** [144-176]：输入语义解析一层，纯增量、零风险，直接补上我方"无 shape 维度"里最危险的一维（转置/方阵歧义）。
2. xju 的 **useCube cost 判据** [240-241]：一行布尔表达式决定要不要走 cube 路，是"我方只有 dtype 维度"到"有形状维度"的最小一步。
3. ceprei 的 **16 尾部规则意识** [737] 与 **"自算 tile 数"教训** [690-692]：这两条是纯知识（不是代码量），我方一旦开始拆 tile/定 blockDim，第一条就会撞上 507015 或脏数据。

**不要搬的**：ceprei 的特化规则塔整体（依赖其 kernel 侧十余个专用引擎 key 及配套实测调参）；我方若走 xju 式"固定 tile 32x128 + AIV/MIX 双路"，404 行就是完整蓝图。

---

*行号核对方式：全文 Read（ceprei 除 427-667 路由段）+ 关键行 Grep 回核（TilingFunc 427、SetTilingKey 各处、GetTilingKey 各处、InferShape 1577）；文中实测数字均抄自源码注释原文。*
