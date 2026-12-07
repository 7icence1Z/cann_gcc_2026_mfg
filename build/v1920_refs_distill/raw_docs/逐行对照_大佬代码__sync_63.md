# sync_63 · 滚动批 A（昇腾算子开发/超人的小手子/354）手册增补（不直接改 playbook 原文件）

> 来源：63 号（3 目录族 8,368 行：Trunc 完整仓库 4,430 行 / GatherV3 样例脚手架仓库 3,043 行 / ReduceLogSumExp 354 目录 2,044 行，kernel 部分与 60 号重叠已交叉引用）。行号均为各队本地行号。

## R2 死亡名单新增

- 昇腾算子开发 broadcast_v2_kl.h L110-118：两个 `bool needBroadcast(a,b)` 重载漏写 return——UB 垃圾返回值；同文件 L158/L186 裸 `*new` 泄漏 ×2。
- 昇腾算子开发 trunc.cpp L27-28/L79：注释"获取设备的核心数"实为 `CORE_NUM=1`+`SetBlockDim(1)`，2024 冠军赛基础性能提交单核跑。
- 超人的小手子 op_host L21/L34：`out_ndarray` 局部数组未填充即 `set_out_ndarray` 下发——栈垃圾进 tiling（kernel 恰好没用才没炸）。
- 超人的小手子 op_host L49-55：InferShape `*y_shape=*x1_shape` 输出抄输入，GatherV3 语义错误，靠宽容校验链路才跑通。
- 超人的小手子 op_host L91 属性 `negative_index_support` 登记但 kernel 全文无负索引实现。
- 354 host L51-53：`// why crash??` + `if(false)` 锁死 key200 整条路径，KernelJustCopy 156 行死码陪葬，崩溃根因未查。
- 354 host L98/L144/L193/L261：4 处 `printf("shape...")` 调试残留进提交，每次 tiling 白打 IO。
- 354 host L114/L160：`tmp = loopCntPerBlock/(tileLenMin/stride)`——stride 32B 对齐后可略超 tileLenMin（fp16 8192→8208），分母取 0 后续除零；仅边界形状触发。
- 超人的小手子 kernel L9-16：`compute_dims_product` 中间量 `int product`（32 位）乘 uint64 shape，大维度积溢出。
- 超人的小手子 kernel L47-82 + host L39：SetBlockDim(1) + 纯 GM 三重标量循环无 UB 无流水——功能基线、性能弃权。

## R4 案例库新增（K361-K368，编号硬分配）

- K361 [昇腾算子开发] 对齐自动分派搬运件：DataCopySafe 以 `calCount*sizeof(T)%32==0` 一行在 DataCopy/DataCopyPad 间切换，GM→UB/UB→GM 双向重载合一（copy_kl.h L49-68）；配套 Sync 宏把 FetchEventID+TQueSync 三行压成 `Sync(MTE2,S)`（sync_kl.h L8-13）。触发词：搬运/对齐/手工同步。
- K362 [昇腾算子开发] float trunc 原地 int 往返：输入 buffer 内 `ReinterpretCast<int32_t>` 双 Cast 原地覆盖，省输出队列与 UB 减半（trunc_f32.cpp L59-72）；通用版另加 `Muls(y,y,1)` 强制落地向量依赖（trunc_.cpp L107）——Cast 链尾只被 DataCopy 消费时依赖可能被合并，乘 1 是保险不是废话。触发词：类型转换/原地/依赖链。
- K363 [昇腾算子开发] 核内调试三件套：P 宏两级分派自动分辨标量/张量（debug_kl.h L21-26+L475-486）、GetWidth 查表测列宽免除法含 NaN/Inf/-0.0 特判（L211-295）、RecordCycle 核内 cycle 差分计时 `cycle/50` 折微秒仅 910B（clock_kl.h L26-47）。触发词：printf 调试/制表/计时。
- K364 [昇腾算子开发] sokmak 切糕 + QueuePool：对齐约束下暴力搜 `min max{formerLen,tailLen}` + `[f,n,f]→[f,n+1,0]`/`[0,0,t]→[t,1,0]` 两条合并规则（tiling_algorithm.h L45-108）；QueuePool 按 dtSize×比重×DB 计权均分 UB，goto 收缩环扣 exConsumer 额外占用，CALC 队列不计 DB（tiling_kl.h L81-115）。触发词：核间切分/UB 预算。
- K365 [昇腾算子开发] 量纲系统防写错：CRTP Byte_/Block_/Element_ 三单位互转全带整除断言，非法运算 static_assert 编译期拦截，partition 变参递归切 UB（data_quantity.h L102-781）；配套 CPU mock LocalTensor 供 host 单测（L683-723）。触发词：dtSize/量纲/编译期检查。
- K366 [354] tile 均匀化一行式：`tileLength = tileLenMax - (tileLenMax - total%tileLenMax)/iters` 余数摊进每块，尾块不畸长（host L88/L125/L171）；UB 对账硬公式 `(ubSize/aivNum - itersOut*2*stride*dtSize - 3*stride*4)/dtSize/2/stride` 把双缓冲与 fp32 中转逐项扣除（host L117/L163）。触发词：tile 均分/预算公式。
- K367 [354] 窄行归约三档内核：Inner1 跨行标量循环 / Inner2 repeat-stride 多行一指令 `{1,1,1,0,stride/blkEleNum,0}` / Inner3 GenMask 三情形打包（half stride=16/32/48）+ repCnt≤255 分段循环（kernel L666-966）；行归约侧 SetVectorMask+BlockReduceMax 两级树（L1311-1383）与 padVal=-65504/-inf 在 CopyIn 注入保 exp(pad)=0（L11+L1265-1269）、CopyOut GatherMask 压缩不连续输出（L1482-1501）。触发词：归约/掩码/padding。
- K368 [超人的小手子] 动态属性 GM 绕法：axis 作输入 tensor，kernel 内 `axisGm.GetValue(0)` 读值（gather_v3.cpp L22-23），host 不知轴值只能整 ndarray 下发自算、零核间并行——老框架下"属性运行期才知道"的代价样本；另官方样例 helper 的标量类型表缺 UInt64→ACL_UINT64，同源 5 份中仅 GroupedMatmul 版补了 5 行（L227-230）。触发词：动态属性/GetValue/官方样例缺口。

## R5 触发器新增

- 见到 bool 重载转发函数 → 想到转发后忘 return 是 UB 高发点 → 下次 grep 该文件所有 `bool .*(` 逐个核对 return（broadcast_v2 L110-118 型）。
- 见到 host `*new vector` 取 .data() 存裸指针 → 想到无 delete 无所有权、长跑涨内存 → 下次改返回 vector 本体或 unique_ptr，审计时全局搜 `*new`。
- 见到注释说"获取设备核心数" → 想到下一行可能写死 → 下次核对 SetBlockDim 实参来源，注释≠实现。
- 见到 tiling 下发局部数组 → 想到未填字段就是栈垃圾 → 下次 set 前先 memset 或全字段断言，kernel 侧未用的 tiling 字段也照填（防后人启用）。
- 见到 Cast 链尾部结果直接 DataCopy → 想到依赖可能被合并、乘 1 落地保险 → 下次 Copy 前补 Muls(y,y,1) 或 Sync(V,MTE3) 显式隔断。
- 见到均分尾块 → 想到 `ceil` 均分尾块畸长 → 下次用 354 L88 均匀化一行式。
- 见到 exp 类归约 padding → 想到 pad 值要选"乘性零"（-inf→exp=0）且必须在 CopyIn 注入 → 下次 DataCopyPadExtParams 的 paddingValue 一并设计。
- 见到官方样例文件（pytorch_npu_helper 等） → 想到官方表本身有 dtype 缺口 → 下次 md5 比对同源文件找 5 行级 diff，缺口往往就在 diff 里。

## R11 分诊表新增

| 症状 | 先查 | 判读 | 动作 |
|---|---|---|---|
| host 进程内存持续上涨 | grep `*new`（broadcast_kl.h L158/L186 型） | 裸 new 存裸指针=泄漏 | 改返回 vector/unique_ptr |
| bool 函数返回值不稳定/随机 | 重载转发链是否漏 return（broadcast_v2 L110-118） | 漏 return=UB | 每分支显式 return |
| tiling 传到 kernel 的字段是随机值 | host 局部数组是否未填就 set（超人的小手子 L34 型） | 栈垃圾下发 | 填全或 memset；kernel 未用也填 |
| 记分远低于预期但功能正确 | SetBlockDim 是否写死 1（trunc.cpp L79 / 超人的小手子 host L39） | 单核假并行或真单核 | 换动态核数+核间切分（354 host L78 四级钳位为样板） |
| 边界形状（长度恰在对齐界附近）偶发崩溃 | `tileLenMin/stride` 类整除分母可否为 0（354 host L114/L160） | 分母取 0→除零 | 分母 max(1,x) 或对界内形状单测 |
| Cast 链输出搬运后数据偶发旧值 | 链尾是否缺显式落地（trunc_.cpp L107 Muls(…,1) 型） | 依赖被合并 | 补 Muls 1 或 Sync(V,MTE3) |
| 多队列 UB 超限 | 预算是否手算漏项（双缓冲×2、fp32 中转） | 漏项 | 套 354 host L117 对账公式 / QueuePool |
| 提交后 host 段莫名变慢 | kernel/host 是否留 printf（354 host L98/L144/L193/L261 型） | printf 残留 | 提交前 `grep -n printf` 清零 |
