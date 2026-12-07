# sync_56 · glujvp 族逐行产出的手册增补（不直接改 playbook 原文件）

> 来源：56 号（glujvp 族 10 份独立实现：彳亍口巴/银银是小猫/HustAga/榴莲真好吃/孵蛋/Tangefly Backup+主版/双点博物馆/NoOne/念念不忘 zip，核心源码约 8,295 行，md5 全异无同源副本）。每条一行，行号均为各队本地行号。

## R2 死亡名单新增

- Tangefly Backup half/bf16 假输出：op_kernel L346-360 JVP 主体整段被注释，现码把 sigmoid(x2) 直接当 jvp_out 写出，半精度用例全错；Backup 目录=未完成快照，另含尾核偏移 `(coreId-1)` 真错位（L55-58，主版已修为 `coreId-headCoreNum`）。
- 双点 fp32 padTimes 分支写出错位疑点：nobcastFast.h L158 copyOutPad 基址 `jvpOutGm[batch*iterStep]` 未 /2（half 版 L474 为 `batch*iterStep/2`），padTimes>1 且 batch>0 时错位；同函数 L102 processDataNum 公式 `padTimes*(iterStep/2*sizeof(T)+31)*32/32/sizeof(T)` 括号可疑。
- 双点 bf16 死类：op_kernel 入口 L23-28 把 bf16 绑到 NoBcastFastHalf，专写的标量类 NoBcastFastBf（nobcastFast.h L537-753，217 行）全程不可达。
- NoOne host `=` 代 `==`：op_host L265 SaveOptBaseShape 最后一级条件 `(baseSize = optTiling.optBaseSize)` 赋值当比较，恒真，字典序优选最后一级失效——两变量非常量，编译器不告警。
- 孵蛋 glu_out 复用路径弃用无记录：op_kernel L145-199 ComputeWithGluOut 整段注释 + L301 use_glu_out 开关残留，最终固定走重算版；抄代码前需 diff 判断哪版被实测验证。
- 调试残留三处：Tangefly 主版 op_host L7-15 ENABLE_PRINT=1 + L185-295 数十条 printf 进提交版；孵蛋 kernel 14 处 DumpTensor 注释排；银银 gluGm 死成员（L22/L28 注释掉 SetGlobalBuffer 但成员还在）。
- 声明残留：彳亍口巴 op_kernel L92 声明 4 个 VECIN 队列只用 2 个；Tangefly 主版 L601/828 buffer5 声明未 Init。
- 念念不忘自相矛盾：op_host L255-262 查 GetSigmoidMaxMinTmpSize 得 fp32 maxValue=19616，L246/L106 却强制 SIGMOD_SIZE=16000 覆盖（fp32 预留小于查询上界，靠 API 宽容才没炸）。

## R4 案例库新增（K305-K312，编号硬分配）

- K305 [榴莲] glu 恒等式 5-op 极简 JVP：Div(glu,x1)=s → Mul(glu·s) → Sub=glu(1-s) → Mul(s·v1) → MulAddDst(+glu(1-s)v2)（glu_jvp_fp32.h L78-82），4 流 CopyIn 不读 x2 省 25% 带宽；fp32 maxValue 精度够，fp16/bf16 反走 Sigmoid API（精度分流决策）。触发词：GluJvp/JVP/sigmoid 复用/省 op。
- K306 [NoOne] 两除法共享分母联合产出 s 与 s(1-s)：c=1+e^-x 一次算，Div(a,x1,c)=x1·s、Div(b,a,c)=x1·s²、Sub=x1·s(1-s)（glu_jvp_impl.h L57-73），9-op 手写不用 Sigmoid API——要同时拿 σ 值与导数时的最优手写组合拳。触发词：sigmoid 导数/共享分母。
- K307 [HustAga] 内置 Sigmoid API + glu 换乘法：Sigmoid(b,b) 一条顶 5 条（op_kernel L97），glu=x1·s 重建后 Mul(db,a,db) 直接用 glu 省乘法（L98-104）；CopyIn blockCount 多行 srcStride=stride 跳半行（L77-83）。触发词：Sigmoid API/gl u 恒等式。
- K308 [彳亍口巴] 跳行拷贝 + 双份流水：CopyIn 4 段连拷一次处理两个 repeat 单元（Process i+=2，L33/L41-46）；小 interval 路径 copyParams1 srcStride=interval·4 只拷 x1 跳 x2（L150-160）；fp16 用 ReinterpretCast 把输入 buffer 原地当 fp32 中间量（L287-288）省 TBuf。触发词：对半拼接/跳行/省 TBuf。
- K309 [榴莲] Gather 拆交织对 + 手工事件同步：整对 (x1,x2) 连续拷入，CreateVecIndex(基址)+ShiftLeft(<<2=×4 字节) 预生成字节索引 Gather 抽 x2（glu_jvp_fp32_spec.h L54-78），SetFlag/WaitFlag<V_MTE2> 保证索引先就绪（L56-58）；host 以 blockSize∈[4KB,20KB] 门控特化（L87-92）。触发词：Gather/交织/事件同步。
- K310 [NoOne] tiling 当搜索问题做 + 双缓冲自动开关：base shape 枚举按"核数→tile 数→base 尺寸"字典序优选（op_host L255-362），L2 cacheLine 512B 对齐切割（L285-288），DataCopy 4095/65535 约束判决 baseRowLen（L302-311）；tileNumPerCore==2 时自动关 double buffer 换大 tile（L408-415）。触发词：tiling 优选/double buffer。
- K311 [念念不忘] dim 三路分诊 + Sigmoid 临时空间显式管理：dim==0/末维/中间维三套 kernel+tiling（op_host L231-368），行对齐 srcStride=2·x2_start−x2_start_Algin32（L313），CopyOut 靠 DataCopyPad 自动丢填充（L411）；GetSigmoidMaxMinTmpSize 实测数字入注释（fp32 maxValue=19616/minValue=256，fp16 6528，L255-262）。触发词：dim 属性/Sigmoid tmpSize/多维。
- K312 [孵蛋] workspace 跨核计数器 + 奇偶翻转：workGm(0) 由 blockIdx==0 每次自增，%2 得本次调用奇偶决定正/反向处理（op_kernel L352-363），fp16 无 workspace 写用 GetSystemCycle()%2 替代（L369）；threshold fp32 204800/fp16 409600 才启用——与 hypot 族 ikuyo/124/RIP 的 L2 翻转遍历同源，S5 期流行对抗测时环境手法。触发词：workspace 计数器/奇偶翻转/GetSystemCycle。

## R5 触发器新增

- 见到 JVP/前向值反推中间量 → 想到"输出里已隐含 σ" → 下次先写恒等式变形（s·x1=glu 直接用），fp32 走 Div 恢复（榴莲 5-op），fp16/bf16 走 Sigmoid API 提升算（Tangefly half 完整参照），别一版公式通吃三种 dtype。
- 见到要同时算 σ(x) 与 σ'(x)=s(1-s) → 想到 NoOne 联合产出（s−s²=两次除法共享分母）→ 下次 Sigmoid API 临时空间紧张或需精确控制中间量时套 impl.h L57-73。
- 见到对半拼接输入（GLU/SwiGLU 系）→ 想到 CopyIn 可以只拷一半跳另一半 → 下次用 blockCount+srcStride 隔行搬（彳亍口巴 L150-160），行宽非对齐时套念念不忘 srcStride=2·x2_start−x2_start_Algin32。
- 见到 dim 是 attr 的算子 → 想到 dim 位置决定数据布局 → 下次按 dim==0/末维/中间维三分诊（念念不忘骨架），dim==0 时行与半行地址关系完全不同要特判。
- 见到 big/small 两段式分核 → 想到尾核偏移公式必须 coreId−headCoreNum 成对出现 → 下次用 headCoreNum≥2 的用例验一次（Tangefly Backup `(coreId-1)` 反例）。
- 见到注释掉的第二实现/Backup 目录 → 想到那是作者实测后的取舍现场 → 下次先 diff 两版找"为什么弃用"再决定抄哪版（孵蛋 glu_out 复用弃用、Tangefly Backup 半精度缺公式）。

## R11 分诊表新增

| 症状 | 先查 | 判读 | 动作 |
|---|---|---|---|
| half/bf16 用例输出"像 sigmoid 不像 jvp" | Compute 里 JVP 主体是否被注释 | Backup 型假输出（K305 反例） | 按主版 half Compute（Tangefly L521-588）补全公式 |
| 核数>1 且尾核数据错位 | 尾核偏移是否 `(coreId-1)` 型 | big/small 公式耦合错 | 改 `coreId-headCoreNum`（Tangefly 主版 L55） |
| tiling 优选结果不合预期 | 是否 `=` 误当 `==`（尤其字典序最后一级） | NoOne L265 型静默失效 | 改回比较符并加静态断言 |
| padTimes/多批合并场景错位 | copyOut 基址是否漏 /2、processDataNum 括号 | 双点 L158/L102 型 | 对齐 half 版正确公式重推 |
| Sigmoid API 崩/输出垃圾 | 临时空间是否 < maxValue；长度是否 <32 | tmpSize 不足或标量场景长度违规 | GetSigmoidMaxMinTmpSize 查询；标量按 32 补齐调（榴莲 sca.h L53） |
| fp32 用例数值全对但 fp16 差 1ulp | 回写舍入模式 half/bf16 是否混用 | CAST_ROUND(RINT) 未分流 | 按 Tangefly L577-581 分流回写 |
| 大输入测时波动大 | 是否有奇偶翻转/遍历顺序未固定 | 孵蛋 K312 型或环境偏差 | 确认 threshold 与翻转逻辑是否为有意设计 |
| 修改后行为不变 | 死成员/死类/入口绑错分支 | 双点 Bf 死类、银银 gluGm 型 | grep 入口分支与类绑定，删死码再改 |
