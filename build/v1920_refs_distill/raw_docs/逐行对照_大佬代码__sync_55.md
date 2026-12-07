# sync_55 · glugradjvp 族逐行产出的手册增补（不直接改 playbook 原文件）

> 来源：55 号（glugradjvp 族 9 份：HustAga/NoOne/Tangefly 主版+backup/双点博物馆/孵蛋/彳亍口巴/榴莲真好吃/银银是小猫，约 9,031 行）。每条一行，行号均为各队本地行号。

## R2 死亡名单新增

- Tangefly backup 整 fp32 路径是桩：op_kernel/glu_grad_jvp.cpp L113 主循环 `j<0` 禁用、L188-189 Compute 仅 Adds(x,0) 原样透传、L229-235 TKey1/2 空体——备份目录里躺着能编译的零分实现。
- Tangefly backup 尾核偏移真错：L66-71 `(coreId-1)` 应为 `(coreId-headCoreNum)`，L73-78 尾核长度误用 headCoreGroupNum（主版已修）；大小核公式写错=尾核数据重叠。
- 银银是小猫 fp32 公式偏离题面：kernel L94-114（TKey1 与 TKey2 float 分支同款）`out_a=(db(1−sig)+v_y)·sig` 丢 grad_x_a 因子，同文件 fp16 路径 L352-354 反而正确——同仓库两公式并存。
- 彳亍口巴 fp32 公式偏离：kernel L85-95 把 x_grad 前半当 sigmoid 系数、后半当 glu 系数一符两用；其 fp16 路径 L342-368 是题面公式——fp32/fp16 自相矛盾。
- HustAga fp32 双错：kernel L148-161 不读 x_grad + L154 把 y_grad 槽位当公式中的 a（x1Gm 绑 y_grad，L26）；cast 路径 L203-204 补了 x_grad 但 a 仍取自 y_grad 槽位。
- 双点博物馆 process 循环内改成员：nobcastFast.h L283-286 `padTimes = coreBatch-batch`（fp16 路径 L691-694 同款）把成员变量永久改小，后续 batch 迭代行为漂移。
- Tangefly 主版 host 笔误：L89 vxTotalLength 误用 GetInputTensor(3)（应为 4），未参与决策故无害，复制扩散即雷。
- 榴莲真好吃死类：glu_grad_jvp_sca.h 全文 103 行标量兜底，host 仅发 TKey1/2/3 永不选中；双点 op_def 首输入名 grad_x（host L132）与全族 x_grad 不一致，靠位置绑定侥幸。

## R4 案例库新增（K297-K304，编号硬分配）

- K297 [榴莲] JVP 题面公式的最清晰载体：glu_grad_jvp_sca.h L47-49 四行标量式（db_neg_sig→dgrad_x_a→dgrad_x_b），全族 7 家按此实现；fp32.h L86-122 步骤注释即官方基线话术。移植 JVP 算子先抄题面禁自推。触发词：JVP/题面公式/grad_x_a。
- K298 [银银/彳亍口巴/HustAga] "sig'(b)=sig(1−sig) 惯性"翻车三连：把题面 `grad_x_a·(1−sig)·v_b` 自推成 `sig(1−sig)·v_b`（丢 y_grad 因子，y_grad 已折叠进 grad_x_a）；三家的 fp32 路径同踩、fp16 路径全对。触发词：sigmoid 导数/自推/丢因子。
- K299 [孵蛋] workspace 奇偶计数器反序访存：kernel L438/511 `workGm(0)%2 && len>threshold` 时 chunk 逆序处理、L483 blockIdx==0 每轮 +1——相邻调用交替正反遍历抗 L2 抖动，零额外开销（依赖框架不清零 workspace 的行为）。触发词：workspace/访存顺序/L2。
- K300 [孵蛋] 单队列 6 段布局：L24 一块 inQueue 按 chunksize 切 a/b/da/db/dgrad_glu/grad_x_a，CopyIn 6 条 DataCopy（L238-243）一次出队算完，队列同步次数减半；对比 Tangefly 8 个 inQue。触发词：多输入/队列合并。
- K301 [双点] padTimes 行叠满 UB：host L72-75 算 padtimes，nobcastFast.h L106-113 DataCopyExtParams{padTimes,len,srcStride=iterStep/2} 密排进 UB、L201-204 dstStride 交错写回，小 interval 一次 Compute 摊薄发射；进 UB 密排/出 UB 交错两 stride 方向相反（榴莲 fp32_small.h L59-70、孵蛋 ProcessSlice1/2 L192-232、Tangefly Expand L379-418 独立同构）。触发词：小interval/多行叠搬。
- K302 [Tangefly] 3 参 Sigmoid 借 UB：kernel L187-188 `Sigmoid(x2,x2,outLocal1.ReinterpretCast<uint8_t>(),len)` 把输出队列当 workspace 顶替 TBuf；回写舍入 dtype 分化 half=CAST_ROUND/bf16=CAST_RINT（L753-758）。触发词：Sigmoid/借缓冲/舍入分化。
- K303 [NoOne] CANN 官方 glu 模板级 tiling 计算器：host L90-404 baseRow/baseCol 双维优选 + 512B L2 对齐 + DataCopy 65535/4095 上限退化（MustBeSingleBaseRowLen L285-294）+ DB 关闭启发式（每核 tile==2 时关双缓冲 L390-397）+ GLU_FLAG 一套服务 glujvp/glugradjvp 两算子；kernel 侧 4-zone copy 参数预算（glu_tiling_kernel.h L136-164）与非 32B 对齐专路。触发词：官方模板/tiling优选/退化。
- K304 [孵蛋] dim 由 shape 差分推断：host L28-37 逐维比较 y_grad 与 x 的 shape，首个不一致维即 dim，attr 传错自愈；另 y_grad 输入在 JVP 里数学多余（7/9 家绑定后不读），5 输入≠5 个都要用。触发词：dim推断/冗余输入。

## R5 触发器新增

- 见到 JVP/JvpGrad 类算子 → 想到"题面公式 ≠ 解析微分销 JVP"（y_grad 因子可能已折叠进梯度张量、v_y 项因子分配是题面约定）→ 下次先抄题面公式建逐项因子核对表（K297），禁用微积分自推修正（K298）。
- 见到公式里 grad_x_a·(1−sig) 项 → 想到 sig'(b)=sig(1−sig) 惯性会诱导丢 y_grad 因子 → 下次写 kernel 前先确认 grad_x_a 与 y_grad 哪个是"已折叠"张量，fp32/fp16 两路径公式逐项 diff（银银 L94 vs L352 反例）。
- 见到 5 输入梯度算子 → 想到线性映射的 JVP 用不到全部输入（y_grad 多余）→ 下次先推依赖闭包再定 CopyIn 清单，别按输入个数搬（7/9 家只搬 4 份）。
- 见到同文件 fp32 与 fp16 公式结构不同 → 想到其中一条必偏离题面 → 下次以题面+多数派仲裁，绝不"各自局部正确"地照抄两份。
- 见到连续调用下性能抖动 → 想到 L2/SetCache 布局固定导致的冲突 → 下次用 workspace 奇偶计数器交替正反遍历（K299），注意其依赖框架不清零行为、跨平台需验证。
- 见到小 interval 场景 → 想到行叠满 UB（blockCount>1 + srcStride 行距 + dstStride 交错）→ 下次按 K301 五家同构实现挑一份移植，进/出 stride 方向相反先画内存图。
- 见到 fp32/fp16 UB 预算阈值（1728/2048/6144/1792 差 3 倍）→ 想到预算=UB÷活着的 buffer 数，dtype 改变 buffer 数 → 下次照搬 tiling 阈值必须连 buffer 清单一起搬。
- 见到大小核切分代码 → 想到尾核偏移 `(coreId-headCoreNum)` 与尾核长度 tailLength 两个变量最易写混 → 下次照 Tangefly 主版 L66-71 公式抄，diff backup L66 反例。

## R11 分诊表新增

| 症状 | 先查 | 判读 | 动作 |
|---|---|---|---|
| fp32 用例 WA、fp16/bf16 通过 | 同文件 fp16 路径公式与 fp32 逐项 diff | fp32 偏离（sig(1−sig) 型丢因子 / x_grad 当 sig 用 / a 槽位取错）=K298 反例 | 按题面公式（榴莲 sca.h L47-49）重写 fp32 路径 |
| JVP 结果系统性偏差非随机 | 是否自推公式替代题面 | 解析 JVP 与题面在 v_a/v_b 项因子分配不等价 | 停自推，逐项抄题面建核对表（K297） |
| 大小核用例尾核数据重叠/漏算 | 尾核偏移是否 `(coreId-1)` 型、尾核长度是否误用 headCoreGroupNum | backup L66-71/73-78 型差一错 | 改 `(coreId-headCoreNum)` + tailCoreGroupNum（主版 L66-71） |
| 多 batch 场景第二批起结果漂移 | 循环体是否改了成员变量（padTimes 型） | 双点 L283-286 型成员污染 | 局部变量承接余量，禁改成员 |
| 小 interval 性能差（行均摊不出去） | 是否逐行独立 CopyIn/Compute | 行叠搬缺失 | K301 padTimes 行叠满五家实现任选移植 |
| 备份/checkpoint 目录代码行为与主版不同 | backup 是否桩（j<0、Adds(x,0)） | 桩=能编译零分（Tangefly backup） | 提交前真机跑最小用例；废弃版删或标注 |
| 非 32B 对齐 colLen 越界/脏读 | tileLength 是否按 AlignUp(colLen) 预算、DataCopy 单位是否随对齐切换 | NoOne glu_tiling_kernel.h L103-105 型预算缺失 | 按 4-zone copy 参数预算重排（L136-164） |
| y_grad 相关精度仲裁困惑 | y_grad 是否真被读取 | JVP 里 y_grad 多余（7/9 家不读），依赖闭包只有 x_grad/x/v_y/v_x | 用 shape 差分自检 dim（K304），依赖闭包核对后再查精度 |
