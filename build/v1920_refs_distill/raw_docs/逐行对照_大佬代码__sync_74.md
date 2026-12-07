# sync_74 — eigh 族 4 份对照注释（来源：74_eigh族4份对照注释.md；R4 编号硬分配 K449-K456）

## R2 死亡名单新增

- [R2-k75-1] Sturm/二分递推直接 `p<=0` 计数不钳零：半正定矩阵零 pivot 符号歧义把秩多算 1——三家分别用 `Adds(p,p,-1e-30f)`（jnu :688）、|p|<1e-20 钳到 -1e-20（xd base_s5.h:129-131）、pivotFloor 符号保持（xju spectral.h:369）；漏防即错。
- [R2-k75-2] QL 降序 sweep 忘取反 sin：xju QlSweepDown 用 `(cosine,-sine)`、QlSweepUp 用 `(cosine,sine)`（leaf.h:138 vs :170），漏一个负号整列镜像；QL 与 QR 方向同错。
- [R2-k75-3] workspace 复用 eigenvectors 输出缓冲却不证明全量覆盖（hit gt_ws_leaf=cur_vec，eigh_medium_coop_c.h:337）：任一分支漏写就把中间态当结果漏出；必须像 hit 一样 fallback 组显式 write_out 开关 + 每列无条件重写兜底。
- [R2-k75-4] 逆迭代固定种子向量跨列复用：相邻列收敛到同一向量后正交化代价爆炸——种子必须 invocation-local hash（jnu 747796405/2891336453/2246822519 murmur 系），近重根 gap<1e-4·max 才做列间正交化。
- [R2-k75-5] 跨核广播 pivot 行单缓冲：快核在慢核消费前覆盖（jnu 注释原文 "Two workspace rows prevent a fast core from overwriting"）——必须双槽 (k%2) 轮换。
- [R2-k75-6] Rayleigh 商分母不做零检查：零向量上 NaN 污染全部后续判据——xju DivideOrZero 显式双分量判零（core.h:24-27）。
- [R2-k75-7] upper 三角只测 lower：jnu LoadSmallMatrix `upper?n-1-i:i` 全量翻转、xju 反变换双向遍历 `j=lower_?n_-3U-step:step+2U`——单边测试提交 upper 档必翻车。
- [R2-k75-8] EIGH_PAD 类时序填充被当噪音清理：hit 用 PIPE_S 屏障手工平衡流水（30+ 处、无注释），删任何一个 pad 都可能让"恰好卡线通过"的档位 precision 翻车——整组复制并记录档位。

## R4 案例库新增（编号硬分配 K449-K456）

- K449 编译期 tiling 全量预计算：20 个 constexpr 函数折叠核划分/块边界，`static_assert(sizeof==1516)` 锁 ABI，host 只做形状分发——分档算子 host 样板（hit eigh_host_plan.h:94-142）。
- K450 幂2缩放防上下溢：只取指数位不乘尾数，scale/1/scale 精确无舍入（hit :80-98 ≡ xd :81-91 ≡ xju CenterDiagonal）——任何迭代/除法算子先做，零成本。
- K451 双 float 补偿算术库化：two-sum/two-product（4097.0f Dekker 拆分）+ 精度预算除法 36-44 行内联，配 `#pragma clang fp contract(off)` 局部包算术区——precision 卡 0.999x 的最后手段（jnu basis.h:20-55 优先，xju wide.h 次之）。
- K452 twist 起爆逆迭代：前向/后向连分式 pivot 取失配最小处、单位向量从 twist 处起爆（xju MinPivotTwist spectral.h:390-399 + row.SetValue(twist,1) :358）——病态三对角求解比加迭代便宜一个量级（LAPACK dstevx 移植）。
- K453 符号规范三级 fallback：seam 投影快判 → 扩展精度 QR 探针（jnu TridiagonalBasis::QR 为判符号跑整遍 QL）→ 最大分量 tie-break——四家共识，"输出带不定符号"算子直接套（74 号 1.3/1.4 节）。
- K454 PCR 并行三对角解 + 顺手出 det 符号：奇数行按 2^k 步长分轮 SIMD 消元，O(n) 串行递推 → O(log n) 轮，同时给 inertia 计数——eigh 二分内核 = det 惯性内核同一份递推两用途（jnu PcrSolve/SchurInertia :812-848,:1380-1422）。
- K455 残差自认证 + 局部降级重做：逐列残差/邻列 Gram 相关/集体预算，超标列降级到扩展精度重做——比整体降精度便宜，数值算法最后一道闸（jnu CertifyInverse :1587-1630）。
- K456 AIC Cube 补 GEMM 尾巴：反变换 Q·Z 拆 Gram→5 级 Neumann 精确有限乘积（"no convergence shortcut"）→投影/update 三段 Matmul，5 个 CrossCore 握手号编排双单元流水（jnu cube_backtransform.h:44-133）。

## R5 触发器新增（三段式）

- [R5-k75-1] 触发：写 Sturm/二分/惯性递推的符号计数 → 想到零 pivot 符号歧义（半正定秩多算 1） → 下次循环里先钳零（-1e-30 或 pivotFloor 符号保持）再计数，三家样本任选其一。
- [R5-k75-2] 触发：特征值/特征向量输出 precision 卡在 0.999x → 想到双 float 补偿库（K451）与 twist 起爆（K452）两件现成武器 → 下次先抄 jnu ExtendedFloat + xju twist，再考虑降档。
- [R5-k75-3] 触发：想复用输出缓冲当 workspace 省申请 → 想到 hit 的前提"最后全量覆盖 + fallback 组 write_out 显式开关" → 下次先逐分支证明覆盖，证明不了就用独立 workspace。
- [R5-k75-4] 触发：算子输出带不定符号（特征分解/SVD/旋转） → 想到 K453 三级 fallback → 下次直接套 seam 快判→扩展精度探针→tie-break，不自己发明第五种。
- [R5-k75-5] 触发：看到跨核广播"下一行/下一块" → 想到单缓冲快核覆盖慢核消费（R2-k75-5） → 下次双槽 (k%2) 轮换 + 广播侧注释写明防止覆盖。
- [R5-k75-6] 触发：想清理陌生代码里"无意义的空转宏"（EIGH_PAD 类） → 想到它们是真机调出的时序填充（R2-k75-8） → 下次整组原样搬 + 档位记录，绝不单独删。
- [R5-k75-7] 触发：需要 det 符号/eigh 二分判据 → 想到 K454 PCR inertia 一份递推两用途 → 下次先查 jnu SchurInertia 再写新递推。

## R11 分诊表新增（症状 → 定位 → 判读 → 动作）

- 症状"半正定/对角占优矩阵的特征值个数多 1 或 det 符号错" → 定位 74 号 A2（Sturm 零 pivot 符号歧义） → 判读：递推计数未钳零 → 动作：p 值钳 -1e-30/-pivotFloor 后再计数。
- 症状"特征向量整列镜像/上下档结果不一致" → 定位 A4（QL 降序 sweep 未取反 sin） → 判读：QL 与 QR 方向混用或 s 漏负号 → 动作：核对 sweep 方向与 QueueRotation 符号成对。
- 症状"部分 batch 输出是中间态垃圾值" → 定位 A1（workspace 复用输出缓冲） → 判读：某分支漏写全量覆盖 → 动作：补 fallback 组 write_out 开关 + 无条件重写兜底，或改独立 workspace。
- 症状"近重根 batch 特征向量两列几乎相同、正交化后精度崩" → 定位 A3（种子向量不 invocation-local） → 判读：固定种子导致同列收敛 → 动作：hash 种子（murmur 系常数）+ gap<1e-4 才正交化。
- 症状"跨核三对角化时偶发行数据错乱、小 batch 才现" → 定位 A5（pivot 行单缓冲） → 判读：快核覆盖慢核消费 → 动作：双槽轮换 + 广播侧同步序核对。
- 症状"upper 三角输入结果错、lower 全对" → 定位 A6 → 判读：单边实现 → 动作：循环索引全走 lower_/upper 双路（xju/jnu 样板）。
- 症状"precision 偶发 NaN 且只出现在零向量分支" → 定位 A7（Rayleigh 分母零检查） → 判读：NaN 污染扩散 → 动作：DivideOrZero 双分量判零（xju core.h:24-27）。
- 症状"清理'无用代码'后某档 precision 翻车" → 定位 B3/R2-k75-8（EIGH_PAD 时序填充） → 判读：删了真机调出的填充 → 动作：整组恢复并按档位记录。
