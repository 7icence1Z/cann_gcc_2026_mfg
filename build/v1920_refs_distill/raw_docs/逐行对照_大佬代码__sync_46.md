# sync_46 — 收官：我方 fire 与四队 fire host 逐行手册增补（来源：46_收官_我方fire与四队firehost.md）

## R2 死亡名单新增

- [R2-k46-1] 注释与常量值漂移是隐蔽档位错误源：我方 fire L279-289 注释宣称 v33 已把 BIG_CASE_CAND 131072→196608，但 L289 实际值仍 131072；L367 注释写 65536→8192 而 L376 实为 1024。读代码按注释得出错误档位结论；snnu 重写版终值 196608（snnu kernel:208）证实本版数值停在旧值。
- [R2-k46-2] op_host 提交无编译闸门=灾难：ceprei fire host L64-72 函数头被改成 bool ValidateInputs 并吞掉原 optiling::TilingFunc 函数头，L66-69 局部变量遮蔽形参、L70 自递归、L71 bool 返回 graphStatus、L195 引用全文不存在的 optiling::TilingFunc——按原样编译不过。同一队 swiglu host（42/43 号文档）完好，提交质量可按算子差一个数量级。
- [R2-k46-3] 32B 非对齐守卫"一刀切退化单核"：xju fire host L70-72 n×5×bytes%32≠0 ⇒ blocks=1，尾块不对齐时全量并行归零；正解是 snnu host L57-59 把对齐做成 gb 选择条件（失败换调度道，不归零并行）。
- [R2-k46-4] "多加屏障求稳"是性能税不是安全带：我方 fire L1375-1378 记录每 chunk 一道 PIPE_ALL 使 T9/T10 慢 23%、T11/T12 慢 34.9%；v40（L1126-1139）定位真根因=每 chunk 全流水排空抵消双缓冲红利。删屏障唯一合法依据是读写集合逐条核对（L1346-1354、L1468-1475）。

## R4 案例库新增（K225-K232）

- K225 host-kernel 四常量镜像纪律：host SelectBlockDim 内 SMALL_CAND_H/BIG_CAND_H/CHUNK_MID_H/CHUNK_BIG_H 与 kernel 同名常量逐字一致并注明"事故⑦的教训"（snnu fire host:36-40、:48 复刻 kernel gb/upb/ng），blockDim=kernel 实际 unit 数对齐。
- K226 dtype 相关对齐门控进 host：groupOK = gbWant≥2 且 tailC×6×elemBytes%32==0，elemBytes 按 dtype 取 2/4（snnu fire host:54-59）——同一 candidates 数 fp32 对齐 fp16 不对齐，分组决策必须带 elemBytes。
- K227 units<blockDim 缩核：upb×ng 不足 blockDim 时主动缩，避免空核走启动路径（snnu fire host:62-64）；小档 ≤1024 另有 blockDim cap 8（:42-46）。
- K228 tileRows 均匀回分：超 FIRE_MAX_TILE_ROWS 时不切 [MAX,...,tiny-tail] 而先定最少 tile 数再均分，避免极小尾 tile 多付一组向量 repeat 与屏障（ceprei fire host:108-110）。
- K229 常量归属权=谁使用谁定义：tileRows 上限 FIRE_MAX_TILE_ROWS 放 op_kernel 共享头、host 直接 include，同 Host 换 Kernel A/B 零 ABI 风险（ceprei fire host:28-30、:17-20）。
- K230 blockDim 与数据份数脱钩：whu PATH 54 时 SetBlockDim(cores×4)、PATH 51 时 cores×2，其余恒 cores（whu fire host:160）——blockDim 可表达"每份数据的协作并行度"而非纯数据划分。
- K231 segments 存 log2(cores)：while((1u<<shift)<cores)++shift 编进 tiling，kernel 侧移位代除法；非 2 的幂存 32 当哨兵（whu fire host:155-159）。
- K232 NM 双守卫分派：B≥2（有 priors 冗余可省）且 nUnitsN≥coreNum×5（单元够分核）才走 n-major 路径，否则回退候选区间连续分核（我方 fire:184-185/:202-203；priors 冗余实测 4.59MB/27%，:1150-1154）。

## R5 触发器新增

- [R5-k46-1] 触发：修改任何分档常量（阈值/CHUNK/档位）→ 动作：同 diff 内 grep 该常量全部出现点核对"注释宣称值 vs 代码实际值"（R2-k46-1 案例），并检查 host 侧镜像常量（K225）是否同步。
- [R5-k46-2] 触发：host 对齐守卫的第一反应是"退化单核/退化为 1"→ 动作：改为换调度道（gb 退 1 / 换 PATH），参考 snnu fire host:57-59；xju fire host:70-72 是反面。
- [R5-k46-3] 触发：提交 op_host 或接手外部提交 → 动作：先本地编译并检查函数签名/引用符号存在（ceprei fire host:64-72/:195 损坏案例），函数体内局部变量与形参同名遮蔽重点盯（L66-69）。
- [R5-k46-4] 触发：性能不达预期且怀疑流水被打断 → 动作：grep 每循环体/每 chunk 级 PipeBarrier<PIPE_ALL>（我方 fire:1126-1139 根因注释），候选修法=按节流比降为 PIPE_MTE3/MTE2 或 TQue 化。

## R11 分诊表新增

- "op_host 编译不过/SetTiling 引用缺失"类 → 先查函数头是否被吞并或 namespace 不匹配（ceprei fire host:64-72、:195），再查形参被局部变量遮蔽导致的静默自递归。
- "大用例慢、核数正常、profile 无异常"类 → 先查每 chunk 级全局屏障（我方 fire:1126-1139，慢 23%~34.9% 实测），再查建表段是否每段插 PIPE_V（snnu kernel:562-570，25 道砍到 2 道）。
- "MTE2 流量远超输入体积"类 → 先查 priors 是否被 batch 维重复搬运（我方 fire:1150-1154，冗余 4.59MB/27%），确认分核方向是候选区间连续还是 n-major/slab 优先（K232、14 号:60-61）。
- "换 dtype 后档位/分组行为变化"类 → 先查 host 对齐门控是否带 elemBytes（snnu fire host:54-59），再查 fp16 建表步长是否 12 而非 24（我方 fire:657-658"用错建表=全列错位"）。
