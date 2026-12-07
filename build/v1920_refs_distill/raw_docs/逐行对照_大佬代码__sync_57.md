# sync_57 · argmin 族逐行产出的手册增补（不直接改 playbook 原文件）

> 来源：57 号（argmin 族 8 份：Estelle_Bright/逻格创新/把题做队/经常帮助跷家人/U + HPC+AI/Nyquispei/摆烂队 zip 三份，核心源码约 9,200 行）。每条一行，行号均为各队本地行号。

## R2 死亡名单新增

- U/ArgMin 多核错位：host L159 `SetBlockDim(aivNum)` 但 kernel 全部类（L37-38 等）固定 `Gm_x[0]/Gm_y[0]` 从头算全量——多核重复计算+重复写同一输出，性能=1 核、正确性靠重复写相同值侥幸；同文件 host L55-58 `inputLength[1]` 读长度为 1 的数组越界。
- U/ArgMin 假兜底：kernel L2427-2487 `ArgMin_test` 类 Process 只有 `Gm_y.SetValue(0,1)`，TILING_KEY_IS(999)（L2624-2630）走它——未覆盖 shape 静默"答 1"不崩。
- Estelle_Bright 平面路径输出越界：op_kernel/arg_min.cpp L268 `DataCopy(outGm[...], minIdx, chunk+32)` 多写 32 个 int64，TILE_COL=10240 覆盖后续 plane 输出区（靠重写掩盖），最后一个 plane 越界写 GM。
- Estelle_Bright bf16 末维空实现：L140-143 注释"按需求未实现"，bf16 走 TilingKey=1 时恒输出下标 0——静默错值。
- 把题做队 SetValue 错位：arg_min.h L396 `yTensor.SetValue(i*4, ...)` 在 int64 张量按 4 倍间隔写，CopyOut L475 连续读——tilingKey 2（dimSize==1）路径 rows>1 时读到未写垃圾位。
- 经常帮助跷家人 类型打架：op_host L181-186 InferDataType 输出=输入 dtype，与 OpDef L200-204 声明 int64 冲突；kernel L225/233/259 `Adds(float, int64/float 张量)` 跨类型不在标准 API 面，64bits 版 L72 Cast int64→float >2^53 丢精度。
- Nyquispei 两处笔误：op_host L31 `GetBool(false)` 取到 attrs[0]（dim）当 keepdim；L146 dim4_2 补尾判定 `shapeInf[2]%(buffer_length/shapeInf[2])` 除数应为 shapeInf[4]——尾块丢失。
- 逻格创新 InferShape 空转：op_host L95-101 `*y_shape=*x_shape` 输出 shape 没做归约，keepdim 白算；flatten 分支 L34-41 只打印不处理。
- 摆烂队作弊残留：op_host L32-38 注释掉的"定向弄错第一样例"代码（repeat==1&&cycles==1000&&interval==1→cycles=1）——调试硬编码入仓反面教材。
- 全族 8 份 NaN 零处理：argmin 语义下 NaN 恒不被选中（比较恒假），与 torch.argmin（返回 NaN 首现位置）不一致；评测集含 NaN 时全员翻车。

## R4 案例库新增（K313-K320，编号硬分配）

- K313 [把题做队] 二维 DataCopyPad 跨轴搬运：`DataCopyExtParams{rows, cols*sizeof(U), (dimSize-cols)*sizeof(U), 0,0}` 一次 MTE2 搬"每行 cols 个、行间跳 dimSize"（op_kernel/arg_min.h L367-383）+ host 七级 tiling 分诊（batchSize/dimSize/chunkRows 三因子×UB 容量，op_host L84-142，UB 公式"分子分母同乘 8 防整除截断"L115）+ 归约维长 1 恒零快路（arg_min.h L30-44）。触发词：跨轴归约/DataCopyPad/tiling 分诊。
- K314 [U/Nyquispei] 高维 mask 迭代 ReduceMin：`mask={1,0}` 独热选列、每轮 `mask<<=1`、一次指令归约"整列跨 repeatTimes 行"、下标 `/copy_num` 还原列号（U op_kernel L179-191 half 版 mask[2]、L558 float 版 mask[1]；Nyquispei L620-627）；列搬运两条路——U SliceInfo 一条指令（L164-169）vs Nyquispei 逐列小 DataCopy 拼 tile（L615-617）。触发词：跨轴归约/mask 迭代/SliceInfo。
- K315 [Nyquispei] int64 无损比较孤本：`Copy(tmp1, x, mask, repeat_time, {1,1,8,8})` 按位原样拷 int64（L372）+ `Min<TYPE_X>(x,x,tmp1)` 在 int64 视图直算（L380-382）——全族唯一不 Cast 到 float 的 int64 方案；但其 `Min+Sub+CompareScalar(EQ 0)+Select` 判零链平局取后者（L382-385），与 torch.argmin 取先者相反——继承结构必须换 Compare(GT)+Select。触发词：int64 比较/Copy 间隔/Sub 判零。
- K316 [摆烂队] outQueue 双段复用：一块 VECOUT 张量前半存最小值、后半（偏移 interval_32 元素）存 float 下标，`Compare(LE)+Select+Min` 三条/轮，最后一轮 Compute1 省 Min（L976-1024），收尾 `Cast(yLocal.ReinterpretCast<int64_t>(), yLocal[interval_32])` 就地覆盖（L1024）——省两块 TBuf；对比长度用 interval_32（对齐）、数据长度用 interval（有效）两种长度混用（L929-931）。触发词：UB 腾挪/双段缓冲/对齐长度。
- K317 [Estelle] 软件流水行归约 + 位模式穿透：跨轴平面路径"先 CopyIn(r+1) 再 ComputeRow(r)"吃满双缓冲（op_kernel L252-259）；`*reinterpret_cast<float*>(&r)` 把整数行号按位喂 Select 标量通道（L205/258/262，依赖标量按 32 位寄存器原样传递）；输出缓冲三重复用——int64 输出张量先当 CmpT 最小值缓冲再偏移当差值缓冲（L246-248）。触发词：软件流水/位穿透/缓冲复用。
- K318 [Estelle/经常帮助跷家人] argmin 平局语义的正反两方向写法：mask=旧≤新（LE，经常帮助跷家人 L81-83/摆烂队 L929-931）或 mask=新≥旧（GE+Select 真保旧假换新，Estelle L219-220）都取先者；Select 语义"mask 真选 src0"是方向错误的根源，逻格/U 用 Sub 判零绕开 Compare 但把平局让给后来者。浮点存下标 2^24 上限为共同软肋（经常帮助跷家人 L83 等五份）。触发词：argmin/平局/Select 方向。
- K319 [把题做队/逻格] Cast 升位类型策略分层：float 直通 / half,bf16 CAST_NONE 升 float / int8,uint8 两跳（→half→float，310B Cast 指令约束，把题做队 L490-502） / int32,int64 CAST_ROUND 升 float / int64 再叠加 operatorTimes=2 的 int32 视图搬运（把题做队 arg_min.h L257-267+L272）——8 位先升 16 位是全族一致隐藏规则。触发词：Cast 升位/两跳/int64 视图。
- K320 [经常帮助跷家人] 四类位宽复制与退化快路：64/32/8/兜底四个类同骨架复制 270 行×4 只换 Cast 行（L7-621）——反面：复制粘贴演进成四份漂移；正面：归约维长 1 的 ComputeFast 批量写 0（L121-132）与把题做队 key1 恒零快路构成退化情形专路标准件。host UB 预算按位宽分档 ubDataNumber 26/15/10/6（L65-76）——魔法除数必须配自家 InitBuffer 块数，不可跨队抄。触发词：位宽分类/退化快路/UB 预算。

## R5 触发器新增

- 见到 argmin/argmax 类"值+下标双归约" → 想到硬件 ReduceMin 第 5 参数 isIdxMetric=true 时下标打包在结果第 2 个元素（GetValue(1)），half 用 uint16、float 用 uint32 位重解释 → 下次直接套摆烂队 L47-57 最短范本，别手写 Compare 链再补硬件归约。
- 见到跨轴归约 → 想到 GM→UB 有两条硬件路：二维 DataCopyPad{rows,cols,stride}（K313）与 SliceInfo 切片（K314），逐列小 DataCopy 循环是下策 → 下次按 dtype 对齐情况二选一，禁逐列循环。
- 见到 int64 参与比较 → 想到 Cast-to-float >2^53 丢精度、float 存下标 2^24 封顶 → 下次 int64 比较用 Nyquispei Copy 位拷+Min(int64 视图)（K315），下标张量用 int32 视图 Select（Estelle L223-229 模板）。
- 见到 Min+Sub+CompareScalar(EQ) 判零链 → 想到它省一次 Compare 但平局取后者 → 下次 torch 语义算子换 Compare(GT/GE)+Select，判零链只用于不保平局的场景。
- 见到 Select 方向可疑 → 想到 AscendC Select 是"mask 真选 src0"，五份实现全靠单点用例才定稳方向 → 下次新写 Compare+Select 先跑一个 [5,3]/[5,7] 平局用例验证。
- 见到 SetBlockDim>1 → 想到必须对账 kernel 内 blockIdx 使用点（U 队整文件只写 Gm_x[0]） → 下次多核审计 grep `GetBlockIdx` 计数，零出现即单核假并行。
- 见到宏包 printf/日志（OP_LOGD/T_LOG/S_LOG） → 想到宏体展开 `{}` 会连语法错误一起吞（把题做队幽灵成员 `_tilingContext`）→ 下次裁剪调试宏保留全量编译验证，或直接删调用点。
- 见到 8 位整型 Cast → 想到 310B 无 int8→float 直达，必须两跳（int8→half→float） → 下次 CastInput 分层照把题做队 L490-502 抄。

## R11 分诊表新增

| 症状 | 先查 | 判读 | 动作 |
|---|---|---|---|
| argmin 平局用例 WA（下标偏移 1） | Compare 方向与 Select src0/src1 顺序；是否 Sub+EQ 判零链 | 判零链=平局取后者（K315 反例）；方向反=全错 | 换 Compare(GT/GE)+Select 保先者（K318） |
| int64 大数输入 WA | 是否 Cast CAST_RINT 到 float 比较 | >2^53 丢精度（逻格 L157 等四份） | 换 Nyquispei L372-392 Copy 位拷+int64 视图 Min |
| dim>1600 万或全局大归约下标错 | 下标是否存 float 张量 | 2^24 精度上限（五份共有） | 换 int32 下标张量+Estelle L223-229 整型路径 |
| bf16 末维归约恒输出 0 | 对应 tilingKey 分支是否空实现 | Estelle L140-143 型空分支 | 补 Cast→float→ReduceMin 路径 |
| 性能=单核但 SetBlockDim=N | kernel 内是否用 GetBlockIdx | 零出现=假并行重复计算（U 队） | 补 blockIdx 切分或改 SetBlockDim(1) |
| 输出 shape 与 torch 不符 | InferShape 是否真做归约 | `*y_shape=*x_shape` 型空转（逻格等五份） | 抄 Estelle op_host L79-125 完整 InferShape |
| 跨轴归约慢（逐列 CopyIn） | GM→UB 是否逐列/逐行循环 | 循环=下策 | 换二维 DataCopyPad（K313）或 SliceInfo（K314） |
| UB 分配小/高维 ReduceMin 内存错 | workspace 尺寸是否按 firstMaxRepeat 精确算 | 逻格 L38-43 公式=标准 | 照抄 iter1AlignEnd 公式 |
| 尾块结果缺失（最后几列不更新） | host 补尾判定除数是否抄错 | Nyquispei L146 型笔误 | 核对被除数与除数指向同一 shape 位 |
