# sync_20 · k20（pinv_stable.h :206-2034）待合并条目

> 出处全部为 `whu_hyosungsink/code/pinv/op_kernel/pinv_stable.h` 行号。
> 注：本段注释无 µs/% 实测数据，R2 条目均为结构性证据（已在文档中声明）。

## R2 死亡名单新增

- 全列更新消元列矩阵——被证伪：主元列之前的列不再更新（:1028 `(p+1)/64*64` 起点；面板版 :1464-1465 `liveBegin/liveLimit` + `consumed` :1463），下三角工作纯浪费，零精度代价。
- 逐元素 SetValue 输出行结果——被证伪（对大 t.m）：AccurateSquare :647-651 每行 t.m 次 SetValue/GetValue 标量往返，同文件 :1228-1231 已示范 Gather 逆置换 + DataCopyPad 行输出；兜底路径叠加最慢输出是自我拖累。
- 失败路径直接 fallback 不回收——被证伪：RebudgetWaveScratch（:1564-1612）把 freedRows 连同 batchPrecision 区重切 12 slot，t.inverseTile 反而可能变大（:1573 `(12*initial+unused)/12` + :1575 整除校验）。

## R4 案例库新增（K17+）

- K17 方向性错误：跨核消元屏障"按角色"发放但漏了主元核。症状：主元交换后 tileHigh 偶发脏数据、随机错。根因：:1027 只对 `core != pivot%cores` 发 MTE2_V，主元核 :1006 的 DataCopy(MTE2→V) 之后 :1030 MulAddDst 直接读同一块，仅靠 :1024 PipeBarrier 隐式兜底。证据：:1004-1007 与 :1027 对照。修法：主元核同样发 MTE2_V，或证明 DataCopy 结果只经 V 管道消费。
- K18 方向性错误：两级归约掩码 0x5555 当无限扩展用。症状：t.cols>512 时选出的主元错/索引越界，无报错。根因：summaryMask 只有 8 个字节对（:1100/:1338），`(1<<(2*summaries))-1` 超位静默截断。证据：:1100 掩码定义。修法：ta­tiling 加 `summaries<=8` 约束，或超限时降级标量 else 分支（:1144-148 已有现成兜底）。
- K19 方向性错误：prepared 路径输出照常除 power。症状：精化结果整体偏差 power 倍。根因：prepared 时 result 存缩放域值，输出因子是三元 `valid ? 1.0f/power : 1.0f`（:1224/:1508/:1724），照抄"还原缩放"公式会二次缩放。证据：:1237 kPrepared 缓存的 power 语义。修法：精化域内统一，出口一次性还原。
- K20 方向性错误：模板函数内定义局部 `constexpr stride` 遮蔽成员。症状：同名字段两套语义，PAD 档位错一档 UB 越界。根因：:833 `constexpr uint32_t stride = 2*PAD+8` 遮蔽类成员 stride。证据：QuickLocalInverseLogicalGeometry 全函数。修法：局部量改名（padStride），或 static_assert(PAD 档位 ∈ {40,48,56,64})。

## R5 触发器新增

- 看到"每列找 max + 跨核交换"→ 想到：列 Gather + WholeReduceMax 位掩码一次归约；组内多 chunk 用两级归约，第二级掩码 0x5555 字节对，idx 解码 `/2`（:1130-1137）。
- 看到"病态但接近可用"的矩阵 → 想到：prepared 二档状态机——三标量 (total,inverseTotal,power) 存 GM kPrepared（:1237），kGroupFlags 编码 1/2/0（:1239），下一 kernel 读回直接精化（:1760-1766）。
- 看到"失败路径释放了 UB"→ 想到：Rebudget 式重切——candidate=(12*initial+unused)/12，while 校验整除（:1573-1575）。
- 看到"候选行要带元数据跨核传"→ 想到：8 float 包头打包进行本身一次 Store（:936-937），下游 Copy 一次收齐（:993-994），省 meta 往返+同步。
- 看到"逐行/逐元素 SetValue 输出"→ 想到：Gather 逆置换（:1501-1502）+ DataCopyPad 行输出（:1230）。
- 看到"旋转/Jacobi 每轮全量重算范数"→ 想到：changed < ratio*cols*(cols-1) 才开 cached 增量（:1850/:2006），cached 模式 a=d 存 s 槽增量更新（:1829/:1837-1841）。

## R11 分诊表新增

- 主元交换后偶发脏数据 → grep `MTE2_V` 于 pinv_stable.h → 查 :1027 是否覆盖主元核路径（:1006 DataCopy 后无屏障）。
- 大列数（>512）选主元错 → grep `0x5555`（:1100/:1338）→ 算 summaries=(cols+63)/64 是否 >8。
- 精化后结果整体差一个固定倍数 → grep `1.0f / power` → 查三元 `valid ? 1.0f/power : 1.0f`（:1224/:1508/:1724）走的是哪个分支。
- UB 越界且列数在模板分档边界（40/48/56/64）→ grep `2 \* PAD \+ 8`（:833）→ 确认局部 constexpr stride 是否遮蔽成员、档位路由（:908-914）。
- 分组求解后部分 batch 未处理 → grep `kGroupFlags`（:1054/:1239）→ 读回位图 `>1.5 → bit(peer+4), >0.5 → bit(peer)`（:1246-1247）核对 accepted 位是否拼对（valid=低 4 位，prepared=高 4 位）。
