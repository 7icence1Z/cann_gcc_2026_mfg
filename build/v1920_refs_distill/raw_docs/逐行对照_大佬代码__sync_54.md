# sync_54 · fmin 族逐行产出的手册增补（不直接改 playbook 原文件）

> 来源：54 号（fmin 族 9 份：124/NSSS/ikuyo/nanan/xt5/拿了橘子跑/镇魂曲 7 份 + 摆烂队 Fmin_zip 现版+checkpoint 旧版，核心源码约 11,300 行）。每条一行，行号均为各队本地行号。

## R2 死亡名单新增

- nanan/fmin 整实现死码：op_kernel/fmin.cpp L119-160 Compute 全注释、L200/203 入口仅 `;`，host 338 行 tiling 白算；提交必 0 分不崩。
- 摆烂队 Fmin_zip int64 假实现：fmin.cpp L100-103（B1/B2/B2_1 同款 L230-233/532/677-679）`Min(int32视图, n*2)` 高低位独立取 min 拼接，产生不属于任何输入的假值（x=0x...02_00000001 vs y=0x...01_00000002 例）。
- ikuyo int64 截断：op_kernel/fmin.cpp L189/208 Cast int64→int32 比较，|v|>2³¹ 丢精度，host 却声明支持 DT_INT64。
- 拿了橘子跑 host dataWidth 硬编码浮点三档（op_host/fmin.cpp L155-161）：int8/int16/int64 按 4B 算对齐预算全错。
- 注释残骸堆：拿了橘子跑 kernel L139-142/326-329/544-547/613-616 四处旧实现留尸；摆烂队 B1_1 L321-341 二十一行注释循环；易被后人当活代码抄。

## R4 案例库新增（K289-K296，编号硬分配）

- K289 [124] fmin NaN 语义正解：Compare(LT) ∥ Compare(other,other,EQ)+Not+Or → Select（op_kernel/fmin.cpp L90-95），"other 是 NaN 时取 input"补齐 IEEE minNum；全族 9 份仅此一份做对，NSSS 用 LE 方向 x2=NaN 时错（L95-96），其余 6 份裸 Min 直接缺语义。触发词：fmin/fmax/NaN/minNum。
- K290 [124/xt5] int64 无原生 Min 的位拆门控：GatherMask 拆 hi/lo 32 位 + hi EQ 比较 + Select 整体取赢家一侧 + Broadcast 生成 [0,0,1,1..] 索引 Gather 重组（124 L320-363；xt5 L246-314 含 Adds±0x80000000 门控更稳）；反例=摆烂队 L100-103 独立拼 min 出假值。触发词：int64/比较/拼接。
- K291 [124] 广播双阶段工程：host stype 分流（低维 32B 对齐走核内快路，host L89-93；否则 workspace 物化 + parity 乒乓 + CrossCoreSetFlag/WaitFlag，kernel L465-546）；核内快路行复制用 CopyRepeatParams{1,1,8,8} 对数倍增（L668-676），log₂ 次拷贝铺满 tile。触发词：广播/行复制。
- K292 [nanan] 空壳提交：编译过 ≠ 有实现；host 完整 tiling + kernel 空转的组合最隐蔽（不死机、直接 0 分）。防呆=提交前真机跑最小用例三连（NaN/±0/int64 交叉低位）。触发词：注释掉的实现/空入口。
- K293 [xt5] 索引映射广播：mapIndex 向量化逐维解坐标（Div/Cast_FLOOR/Mul/Sub，fmin.cpp L93-128）+ 事件对同步 DataCopyPad + 字节索引 ShiftLeft + Gather 重排（L131-167），广播展开零物化；5 个 broadcast 头共享同一 Compute 骨架只换 CopyIn（模板复用组织）。触发词：广播/Gather/索引。
- K294 [拿了橘子跑] 标量逐元素广播反面：MyBroadCast 双 for 逐点赋值（kernel L11-30）+ host dataWidth 硬编码（L155-161）——通用兜底可以，主路径必换行复制/Gather；host sizeof 分支必须查表。
- K295 [摆烂队] .ipynb_checkpoints 考古价值：旧版 KernelFmin_half 专类（1004 行）→ 现版 DTYPE_INPUT 模板 + bf16 专设 B1_1（768 行），演化史直接可 diff；另 B1_1 L306 行尾注释留痕四轮调参（9728/9824/10752/13824→10496）。触发词：checkpoint/调参留痕。
- K296 [ikuyo] 维度合并 + FirstBroadcast：host 相邻同 broadcast 状态维合并压 ≤4 维（op_host L77-90）；首维广播标量常驻一次 cast、跨行复用 Min（kernel L576-623）；小 shape 动态 blockDim（L105-108）。触发词：维合并/标量常驻。

## R5 触发器新增

- 见到 min/max 类二元算子直接套 Min/Max 指令 → 想到 NaN 语义分野（fmin=minNum 透明 NaN，minimum=传播）→ 下次先查测试集是否含 NaN，含则套 124 三件套（Compare ∥ Compare(x,x,EQ)+Not+Or+Select），不含且确认指令行为才可裸用。
- 见到 int64 拆 32 位比较 → 想到"hi/lo 独立 min 再拼接会产出假值" → 下次 hi 定胜负后 lo 整体 Select 取一侧，禁摆烂队式双倍长度 Min。
- 见到 bf16 分支 → 想到 bf16 需升 float 且升完 NaN 问题原样带回 → 下次升 float 后仍要补丁（124 L444-449）。
- 见到广播实现 → 想到策略随广播维位置而变（末维标量=Mins/Duplicate；非末维=行复制/Gather；任意 shape=kernel 内 stride 引擎兜底）→ 下次按维位置选路，别无脑物化。
- 见到 Compare 掩码参与 Or/Not → 想到位运算按 uint16 数长度（除 16）而掩码按 uint8 每元素 1 字节 → 下次长度换算先写 `compare_size/16`。
- 见到 .ipynb_checkpoints/Backup 目录 → 想到历史版本可 diff 考古 → 下次 md5sum 全查时连 checkpoint 一起算。

## R11 分诊表新增

| 症状 | 先查 | 判读 | 动作 |
|---|---|---|---|
| fmin/fmax 含 NaN 用例 WA（NaN 传出或取错侧） | grep `Min(`/`Mins(` 看是否裸指令；再查掩码方向 | 裸 Min=缺语义；LE+Select 方向=半错（x2 侧 NaN 错） | 套 124 L90-95 三件套（K289） |
| int64 比较结果"两输入都不等于" | 是否 int32 视图双倍长度 Min | 是=假值 bug（K290 反例） | 换 xt5 L246-314 位拆门控 |
| bf16 用例 NaN 行为与 fp16 不一致 | 是否升 float 后裸 Min | 升 float 不带补丁=NaN 又回来了 | 补丁三件套（124 L444-449） |
| 记分 0 但编译通过、不崩 | kernel 入口分支体是否空/全注释 | 空壳提交（K292） | 真机跑最小用例后再交 |
| 广播场景异常慢 | CopyIn 是否标量逐元素赋值（拿了橘子跑 L11-30 型） | 标量循环=慢路 | 换行复制（K291）或 Gather（K293） |
| int8/int64 对齐相关 WA | host sizeof 表是否只写了浮点档 | dataWidth 硬编码（K294） | host 查表补全 dtype 宽度 |
