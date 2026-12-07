# sync_65 · 滚动批 C 逐行产出的手册增补（不直接改 playbook 原文件）

> 来源：65 号滚动批 C（bitwiseleftshift3 1,463 / logcumsumexp_zip 1,413 / fractionalmaxpool3dgrad_zip 1,367 / fresnelcos_zip 1,330 / argsort_zip 1,023，共 6,596 清单行；GluJvpBak 1,264 行因 host 与 k55 已覆盖实现 md5 全同按"同源只记一行"归并跳过）。实际逐行约 5,355 行 + diff 对照约 750 行。行号均为各队本地行号。

## R2 死亡名单新增

- Tangefly/BitwiseLeftShift3 host L304-306 把 x2 末维==1 的广播 SetTilingKey(8)，kernel :1035-1037 该分支全空——该 case 输出未写；一代"Process 全注释"、二代"key8 空分支"（k51 结论）三代仍以新形态复现，家族性陷阱要按代查。
- 摆烂队/Logcumsumexp_zip kernel :31 与 :581 两处 Init 内 `while(1)`——两条路径 Init 即死循环，Process 永不执行；checkpoint 对比证明为后期误加（ckpt 版无）。
- 摆烂队/Argsort_zip kernel 四个 TilingKey 分支三个坏：key1/key2 `Process(); while(1);`（:821-832）不退出；key3 Init 后 while(1) 在 Process 之前（:843）——该分支永不执行，其后 for(16) Process 若能到达还重复算 16 遍。
- 摆烂队/Logcumsumexp_zip KernelLogcumsumexp_1 硬编码 half（kernel :16 `(__gm__ half*)input`）却接全部 dtype（host OpDef 声明 BF16/FLOAT/FLOAT16）——1-D float/bf16 输入按 2 字节错读；且 Init 分配 ~210KB tile 队列/tmpr 全部未用（Process 纯 GM 标量 :145-152）。
- 摆烂队两处"使第一个样例错/使第一个用例错误"故意实验注释：fmax3dgrad host :41-48（checkpoint 版该块 THWO/=2、THW/=2 处于**启用状态**，diff 实锤）、lce_zip host :34-35——引用别人代码时此类块必须连 checkpoint 一起 diff。
- Tangefly/BitwiseLeftShift3 InferShape 抄 x1（host :320-325）——广播 case 输出 shape 错；同批 argsort/lce_zip 同写法恰好语义正确，"抄输入"对错取决于算子语义，不能靠惯性。
- 摆烂队/FMaxPool3DGrad_zip 分核魔数四处硬编码：host SetBlockDim(40)（:54-56）、kernel 4×10（:127-130）、bf16 类 20×2（:411-414）、InitGlobalMemory 分段 /40（:67-68）——改核数四处联动，漏一处即静默错分。
- HPC+AI/FresnelCos_zip cos 泰勒第一步 `Muls(sj, p3, COEF_COS[0])` 用 φ 而非 φ²（v1 :426，v2 同位）——比正确 Horner 少一个幂次，最高 ≈1.147e-11×π^13×(π−1)≈7e-5 绝对误差，压半精度容差线；sin 侧 :475 结构正确可对照。
- 摆烂队/Argsort_zip host 对 interval==1 且 cycles>6144 无守卫（固定 6144 缓冲 kernel :28），kernel :839 又以 `cycles>=5120→2000` 魔法钳位兜底——大 axis 输入越界；stable 属性读取未用（host :17）。

## R4 案例库新增（K377-K384，编号硬分配，本批 8 条）

- K377 [摆烂队 argsort] 全硬件排序网络：`Sort32<half>(tmp2,tmp1,idx,192)` 6144 元素 + MrgSort4 四级 32→128（repeatTimes 48）→512（12）→2048（3）→末级 3 源 validBit=7（kernel :102-148）；升序 Muls(−1) 翻负（:98-101）；GatherMask mode2 抽 (值,索引) 对的索引（:151）。触发词：argsort/sort/top-k/Sort32/MrgSort。
- K378 [摆烂队 argsort] 列式访存三件套：跨行抽列 `DataCopyExtParams{行数,32B,行距−32B}`（:364）+ Gather 字节偏移列抽取（tmp_offset=index×32，:314/:380）+ Scatter 写回（tmp_offset1=index×32/esz×8，:316/:431）——沿非末轴扫描/排序通用骨架。触发词：非末轴/列式访存/跨行 Gather。
- K379 [摆烂队 fmax3dgrad] 跨核 GM 清零同步五步：40 核分段 InitGlobalMemory + SyncAll + SetFlag/WaitFlag<HardEvent::MTE3_S> 与 MTE3_MTE2 事件对 + dummy `GetValue(0)` 触发（kernel :67-81/:276-290）——MTE3 写与标量读跨流域可见性完整解法，SyncAll 单独不够。触发词：InitGlobalMemory/SyncAll/跨核清零/流同步。
- K380 [Tangefly BitwiseLeftShift3] int8 回绕修复三件套：`CompareScalar(...,128.0f,GE)`（:603）+ `Adds(−256)`（:604）+ Select（:611）——浮点域模拟整数溢出回绕（100<<1→−56）；配套 256B repeat 对齐（host :56-59）。触发词：int8/回绕/溢出语义/CompareScalar。
- K381 [Tangefly BitwiseLeftShift3] 字节偏移 Gather 补全双表恒等式：int16 表 Muls×2（:411）、int8 用 int16 表 ×2（:576）、int32 表 ×4（:795）——倍数=表元素字节数，即 **Gather 偏移按字节计**；SHIFT_MASK[s]=2^(15−s)−1、MUL_FACTOR[s]=2^s 按"元素 s"索引（:447-448）。触发词：Gather 偏移/字节补偿/双表恒等式。
- K382 [HPC+AI fresnelcos] tmpBuf GetWithOffset 别名切缓冲：单 `InitBuffer(15×N×4B)` 按字节偏移切 15 视图，p_data_square 复用 p_tmp_x4 槽、p_data_fn_polevl 复用 p_data_cn_polevl 槽（v1 :188/:225-299）——UB 预算 19→15 缓冲、tile 放大 2.4×；对照 v2 独立 19 缓冲版。触发词：GetWithOffset/UB 压缩/别名复用。
- K383 [HPC+AI fresnelcos] φ 归约+象限折叠全向量：`Mul(x²,π)→Div 2π→CAST_TRUNC 取整→回乘相减`（:405-413）+ [0,π]、[−π/2,π/2] 两轮 Select（:419-423/:464-472）；渐近分支误差自洽（x²π mod 丢位与 1/(xπ) 项幅同步衰减）（:405-508）。触发词：降角/周期归约/fresnel/渐近展开。
- K384 [摆烂队 lce_zip] logcumsumexp 裸概率域三指令 `Exp→Add(累积)→Ln`（ND :623-637）——最短实现但无 runningMax，x>≈88 即 inf；迁移时必须补 runningMax（对照 K 系列 58 号 iamzz/镇魂曲）。触发词：logcumsumexp/概率域/runningMax。

## R5 触发器新增（三段式引导）

- 写 argsort/sort/top-k 时：先问"能否全程 Sort32+MrgSort4 硬件网络"→ 查 K377 参数套（repeatTimes/validBit/末级 3 源）与 K378 列式三件套 → 收益：6144 元素一趟硬件归并，零手写比较循环。
- 多核"先清零再累加"场景：先问"SyncAll 后标量读能否看到 MTE3 写的清零"→ 查 K379 五步模板（分段+事件对+dummy GetValue）→ 收益：不再偶发读到脏值。
- 小位宽整数借浮点算术时：先问"溢出回绕语义谁负责"→ 查 K380 CompareScalar+Adds(−256)+Select → 收益：向量化修复 int8/int16 语义，免手写位运算。
- 用 Gather 做查表/列抽取时：先问"偏移是元素还是字节"→ 查 K381 三处 ×2/×4 证据链 → 收益：避免全表错位；顺带核对表长=Mins 钳位值×2+1。
- 超越函数临时张量超预算时：先问"能否单缓冲 GetWithOffset 切视图+别名复用"→ 查 K382 槽位法 → 收益：UB 少 20%+、tile 反而放大；移植前画槽位生命周期表。
- 周期函数降角：先问"mod 2π 能否 CAST_TRUNC 全向量+Select 折叠"→ 查 K383 → 收益：无标量往返，且大 x 误差被项幅掩埋不必上 double。
- 写 logcumsumexp/累积 log：先问"概率域有没有 runningMax"→ 查 K384 与 58 号三路线对照 → 收益：不重现"大值即 inf"。
- 审查他人提交时：先问"checkpoint 与本体 diff 过吗、有没有'使第 N 个样例错'类实验块"→ 查 65 号 A 类反面（fmax3dgrad checkpoint 启用态实锤）→ 收益：不把故意做错的实验当代码抄。

## R11 分诊新增（症状→命令→判读→动作）

| 症状 | 命令/出处 | 判读 | 动作 |
|---|---|---|---|
| kernel 卡死不退出 | argsort kernel:821-847、lce_zip kernel:31/:581 | 是否 `while(1)` 残留（含 Init 内） | 全文搜 `while(1)`；与 checkpoint diff 定位误加点后删除 |
| 某 TilingKey case 输出全空 | BitwiseLeftShift3 host:304-306 → kernel:1035-1037 | host 键值映射是否指向空分支 | 逐 key 核对 host 分派与 kernel 分支体非空 |
| 1-D 非 half 输入结果全错 | lce_zip kernel:16 vs host OpDef | kernel 是否硬编码 dtype | GM 视图类型与 OpDef 声明逐 dtype 对齐 |
| 大值输入 logcumsumexp 出 inf | lce_zip kernel:623-637 | 概率域是否无 runningMax | 补 runningMax 或改 log 域 online（58 号三路线） |
| 多核清零后偶发读到脏值 | fmax3dgrad kernel:67-81 | SyncAll 后是否缺 MTE3 事件对 | 补 SetFlag/WaitFlag<HardEvent::MTE3_S/MTE3_MTE2>+dummy GetValue |
| 小位宽整数算术溢出语义错 | BitwiseLeftShift3 kernel:597-613 | 是否靠侥幸不修回绕 | 加 CompareScalar+Adds(−256)+Select 三件套 |
| Gather 查表结果系统性错位 | BitwiseLeftShift3 kernel:411/:576/:795 | 偏移按元素还是字节 | 偏移×表元素字节数；核对 Mins 钳位与表长成对 |
| 排序索引/值混乱 | argsort kernel:151/:113 vs :194 | 是否按"对"处理 Sort32 交织输出 | srcList 偏移×2、GatherMask mode2 抽索引、Cast 长度按对算 |
| 超越函数 UB 装不下 | fresnelcos v1:188/:225-299 vs v2:165-183 | 缓冲是否各自独立 InitBuffer | 改单缓冲 GetWithOffset 切视图；别名槽画生命周期表 |
| 半精度容差线上偶发超差 | fresnelcos kernel:426（v2 同） | 多项式 Horner 首步幂次是否少一 | 对照 sin 侧结构逐项核幂次；cos 首步改用 φ² |
