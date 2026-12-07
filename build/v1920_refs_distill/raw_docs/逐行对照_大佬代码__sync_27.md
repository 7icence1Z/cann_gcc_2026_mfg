# sync_27 · DSL 剩余调度手册增补（27 号文档产出）

## R2 死亡名单新增

- 禁止照前文变量推行距：peer_tiles.h L79-85 算出的 pitch 在 L86 被 `pitch = 72` 无条件覆盖，以后值为准。
- 禁止照名猜义生成器死变量：compact.h L67-70（best_1/pivot_1/shift_1）、half_pipeline.h L59（peak）、local.h L115/240/362（condition=1e30 从未比较）均为模板残骸。
- 禁止把 block_atomic.h L419/L422 的 `batch*n*449` 与 L427/L436 的 `batch*n*448` 当同一张表——相差整一个 n，分别是探针原始结果区与选优汇总区。
- cp_scale/cp_sub/cp_shift/cp_iota（compact.h L8-20）在本文件零调用，属死原语，勿复用其"整型通道跑 fp32"写法除非明确做按位运算。
- 禁止把 CompactAligned 当"对齐版装载"：它换了量级上界 2^16（compact.h L782）、动态主元门槛（L787）、负恒等阵（L791），是更严苛验收档。

## R4 案例库新增

- K73 | 宏重绑定换内核：pv_pipeline_rows/peer 在 half_pipeline.h L756-759 重绑为 common.h L946-947 的 PvDslPipelineRows/Peer，同形编排器 PvStageHalfPipeline(L683) 绑 Half 族、PvStagePeerPipeline(peer_tiles.h L387) 绑 Pipeline 族——include 顺序即绑定时刻。
- K74 | in-place [A|I]：local.h L301/426、block_local.h L96 对角元 +1.0 折叠恒等阵，配 recovered/previous 延迟写（L302-304/L97-99）把 -1/divisor 推迟一轮落位，省整块 64×64 单位阵。
- K75 | 位运算取 2 的幂：compact.h L104-105 `(bits+0x7FFFFF)&0x7F800000` 一步得 ≥magnitude 的最小 2 的幂，替代 while 乘除（half_pipeline.h L429-437 是慢版对照）。
- K76 | GM 邮箱自旋+看门狗：peer_tiles.h L217-253 用 DataCacheCleanAndInvalid(SINGLE_CACHE_LINE,OUT) 冲刷 + volatile GM 直读，polls≥10000 判 invalid 降级——AIV 大分工的防死锁模板。
- K77 | 代价探针选块：block_atomic.h L415-429 调 br_quick_strided（window.h L2389 宏→block_local.h BlockQuick L4-170）对候选 64 列块先廉价分解，以 total*inverse_total 当条件数代理选最优块。
- K78 | 8 列 live-window：half_pipeline.h L195-209、peer_rows.h L152-186，consumed=(列%8==7) 决定 live_begin/live_limit，Brcb 开销摊到 8 列且不重复消已消列。
- K79 | 行号藏进 norms：half_pipeline.h L150 写 -(first+column+1) 入 norms 槽，收尾 L253-257 `*=-4, -=4, RINT` 折成字节偏移直接做 gather——排序信息零额外空间。
- K80 | 负恒等阵折叠：compact.h L791 写 -1.0 入单位阵，收尾免一次符号还原；Aligned 档量级上界收紧到 6.5536e4=2^16（L782）。

## R5 触发器新增

- 见 `condval_N` 多连 → 生成器分支已物化为三元选择（peer_rows.h L168-185 六连），按数据流读勿按控制流读。
- 见 16320 → 255×64，MulAddDst 单轮上限，分块循环边界由此派生（half_pipeline.h L138、peer_rows.h L102）。
- 见 `(batch*n*n)*N` 大偏移 → 扁平工作区多区段（N=2/4/6/8/11 为双缓冲+区段号，block_atomic.h L294-301/L394）。
- 见 hp_*/lv_*/bl_*/cp_* 前缀 → half 精度 / local 打包 / bl 索引重排 / cp 定点伪装四族原语，先查族定义再读调用。
- 见 `pitch` 或行距常量二次赋值、`owned=(208-core)/9` 类魔数 → 先 grep 全文该变量全部赋值点再定行距（peer_tiles.h L86、peer_rows.h L34）。
- 见 pv_pipeline_rows/pv_pipeline_peer 调用 → 查当前翻译单元最近一次 #define 绑定到哪个实现（half_pipeline.h L679-682 与 L756-759 两处）。

## R11 分诊表新增

- 方阵 m==n≤32 → PvStageCompact（compact.h L23）/CompactAligned（L704，验收更严）。
- 方阵 33≤n≤64 → PvStageLocal（local.h L16，模板 tiling-key 特化，pitch 120/72/80 三分支）。
- 中大方阵 window 流水 → PvStageHalfPipeline（half_pipeline.h L683）：2 选择者 half 精度 + N 行工作者。
- n==200 硬编码 → PvStagePeerTile（peer_tiles.h L460）：4 列带生产者 + 9 行工作者 + GM 邮箱。
- n%64==0 大阵 → BlockRaw（block_atomic.h L257）：AIC 64×64 块消元 + BlockQuick 探针选块。
- DSL 快路径全败 → pinv_compact.h class Pinv（L7）Jacobi 兜底 + 双浮点升级（L691）+ logicalPivot（L316）。
