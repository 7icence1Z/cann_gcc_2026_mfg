# sync_52 · 52 号文档（copysign 族 13 份对照）手册增补

> 来源：52_copysign族13份对照注释.md（S5 冠军赛 copysign 族 13 份，核心约 10,038 行）。本文仅为增补提案，未改 playbook 原文件。每条格式：条目 | 出处行号 | 一句话。

## R2 死亡名单新增

- R2-S52-1 | 双点 copybig.h:67-70 | 除法法 copysign（Abs(other)/other 得 ±1 再 Mul）在 x2=±0 时 0/0=NaN ⇒ 输出 NaN 必 WA——copysign/sign 类算子禁用除法构造符号因子，一律位域。
- R2-S52-2 | 双点 copysignSame.cpp:74-89 | 浮点比较法 `x2<0 ? -abs : abs` 对 x2=-0.0 判 false ⇒ copysign(x,-0) 得正号 WA；同作者 copysignfloat.h:59 补了 `|| value==-0` 而 Same.cpp 漏补——同一坑两处一补一漏，比较法实现必须带 -0 特判且逐文件对账。
- R2-S52-3 | 宇宙不怎么闪烁 copysign.cpp:95-99 / 榴莲 copysign.cpp:52-57 | CompareScalar(GE,0)+Select 派对 x2=NaN 恒判 false ⇒ copysign(x,NaN) 恒给负号；标准语义符号位取自 x2 位模式——NaN 测点存在即翻车，位运算法（7 家）全部天然正确，比较法（6 家）全部错误。
- R2-S52-4 | 银银是小猫 copysign.cpp:239-266 | host 下发 tiling key3 但 kernel 入口无 key3 分支 ⇒ 该分支静默不执行输出全零/未写——tiling key 下发表与 kernel 分支表必须逐项对账（双点 Same.cpp 入口整段注释同病）。
- R2-S52-5 | Tangefly op_host/copysign.cpp:10 / 双点 copysignfloat.h:27 / 孵蛋 op_host:68 | ENABLE_PRINT=1 提交版忘关、裸 printf、std::cout——host 侧打印每 case 都执行直接进成绩，提交前必须 grep 清零。

## R4 案例库新增（编号硬分配 K273-K280，最多 8 条）

- K273 | NoOne copysign.cpp:118-119 / -1us spec0.h:122-124 | 【Or/And 仅 16 位】AscendC And/Or 不支持 32 位运算，float 位操作必须 ReinterpretCast<uint16> 且个数 ×2（calNum<<=1）；9/13 家撞到并各自解决，是 copysign 族第一硬知识。
- K274 | -1us spec0.h:105-125 / Neptune8 copysign.cpp:237-249 | 【位域三步法】提符号（ShiftRight n-1→ShiftLeft n-1 或 And 0x8000/0x80000000）+ Abs(a)（或 ShiftLeft1→ShiftRight1 清符号，RequiescatInPace copysign.cpp:92-93）+ Or(u16)——NaN/-0 全自动正确、无浮点依赖，sign/polarity 类算子默认起手式。
- K275 | meaningful copysign.cpp:129-137 | 【And+Add 拼接】x1 清符号位后符号位=0，整数加法 (x1&0x7fff...)+(x2&0x8000...) 结果等于 Or，且 Add 支持 32 位——绕开 K273 限制的第二条路（Or 无 32 位而 Add 有）。
- K276 | 彳亍口巴 copysign.cpp:132-135 / 银银 copysign.cpp:146-157 | 【Adds 恒等复制扩 16 倍】Adds(x[off], x, 0) 加 0 即拷贝，1→2→4→8→16 四条指令把广播段扩 16 倍，替代 16 次 DataCopy——固定重复因子的广播展开最优解（两家独立收敛）。
- K277 | -1us op_host/copysign.cpp:44-68 / Tangefly op_host:330-337 | 【相邻广播维折叠】按"该维谁大"打 tag，同 tag 相邻维 zip 乘合并 ⇒ 多维广播压成 ≤3 段，段内连续可整块搬——任何多维广播算子 host 预处理通用件。
- K278 | 榴莲 copysign_broadcast.h:62-160 | 【向量化 mapIndex+Gather】CreateVecIndex 造线性下标 → Div/Cast(CAST_FLOOR)/Mul/Sub 向量指令逐维分解坐标 → 首尾元素差=GM 搬运范围 → 一次 DataCopy 到 UB + Gather 重排——任意广播全程向量化的天花板框架（take/gather/scatter 族通用）。
- K279 | 宇宙不怎么闪烁 copysign.cpp:393-401 | 【2D 搬出】DataCopyExtParams{blockCount=currentVector, srcStride=padding/32B} 一次把整 tile 多行搬回 GM——逐行 DataCopyPad 合并成一条指令，UB 内行 padding 用 srcStride 跳过。
- K280 | Neptune8 op_host/copysign.cpp:89-90 | 【小数据减核】while(totalBlocks<=5*nCores && nCores>1) nCores/=2——小张量主动降核防 40 核每人分不到一块 32B；batch 数小于核数时用 batch 数当核数（L106-107）。

## R5 触发器新增

- R5-S52-1 | NoOne copysign.cpp:118-119 | 看到对 float tensor 直接 And/Or 报编译错或结果错位 → 立刻想到 Or/And 仅 16 位（K273）→ 下次 AI 应 ReinterpretCast<uint16> 并把 calNum×2（float）后再调。
- R5-S52-2 | 双点 copybig.h:67-70 | 看到 copysign/sign 类算子用 Div(other)/Abs(other) 构造 ±1 或用比较分支取负 → 立刻想到 ±0 除法出 NaN、-0 比较判 false（R2-S52-1/2）→ 下次 AI 应一律改位域三步法（K274），比较法仅当评审明确无 NaN/-0 测点。
- R5-S52-3 | 任何算子 NaN/Inf 测点恒 WA 且错误值带固定符号 | 看到错误输出"恒正/恒负"而非乱值 → 立刻想到浮点比较法对 NaN 恒 false 的符号偏置（R2-S52-3）→ 下次 AI 应 grep `CompareScalar|>= 0|< 0` 找符号判定点，改 And/Or 位域。
- R5-S52-4 | 银银 copysign.cpp:239-266 | 看到 kernel 某分支静默不执行/输出未写 → 立刻想到 tiling key 下发与 kernel 分支表不对账（R2-S52-4）→ 下次 AI 应列出 host SetTilingKey 全集与 kernel TILING_KEY_IS 全集做差集核对。
- R5-S52-5 | 广播维重复次数固定（如 16/8 倍）| 看到对同一小段反复 DataCopy 或 16 重循环 → 立刻想到 Adds(x[off],x,0) 恒等复制对数扩倍（K276）→ 下次 AI 应先算复制倍数是否 2 的幂，是则 4 条 Adds 替代全部搬运。
- R5-S52-6 | 多维广播形状分解 | 看到 host 手写多维 stride 展开长循环 → 立刻想到相邻同广播状态维折叠（K277）→ 下次 AI 应在算 stride 前先 zip 合并维度，把循环次数压到 ≤3。
- R5-S52-7 | Tangefly op_host:10 | 看到 host/kernel 里有 printf/std::cout/ENABLE_PRINT=1 → 立刻想到评测计时含打印开销（R2-S52-5）→ 下次 AI 应提交前 grep 打印三件套清零。
- R5-S52-8 | 宇宙不怎么闪烁 copysign.cpp:224-233 | 看到要写 bf16 的比较/转换分支 → 立刻想到 bf16 位模式可 ReinterpretCast 成 fp16 直接 CompareScalar 省一次 Cast → 下次 AI 应对 bf16 比较类操作直接转 fp16 视角。

## R11 分诊表新增

- R11-S52-1 | 症状"copysign 测点 WA，错误值带一致的正负号偏置" | → grep `CompareScalar|CMPMODE::GE|< 0|>= 0`；判读=浮点比较法 NaN/-0 符号偏置（R2-S52-2/3）；动作=改 K274 位域三步法。
- R11-S52-2 | 症状"copysign(x, 0) 出 NaN" | → 先查实现里是否有 Div（双点 copybig.h:67-70）；判读=除法构造符号因子在 ±0 上 0/0=NaN（R2-S52-1）；动作=改 K274/K275 位域或 And+Add。
- R11-S52-3 | 症状"And/Or 编译报错或 float 结果错位" | → 查是否 ReinterpretCast<uint32> 直接调 And/Or；判读=K273 Or/And 仅 16 位；动作=转 uint16 域，calNum<<=1。
- R11-S52-4 | 症状"某 tiling key 输出未写/全空" | → 先做 host SetTilingKey 与 kernel TILING_KEY_IS 差集；判读=R2-S52-4 分支缺漏（银银 key3）；动作=补 kernel 分支或改 host key。
- R11-S52-5 | 症状"成绩比账面多出固定开销/小 case 特别亏" | → grep `printf|std::cout|ENABLE_PRINT`；判读=host/kernel 打印进计时（R2-S52-5）；动作=清零打印后复测。
- R11-S52-6 | 症状"广播 case 慢、非广播快" | → 查广播端是否逐元素 GetValue 读 GM（Neptune8 copysign.cpp:102 反例）与是否每次外层重搬广播端（双点 copysign.cpp:270-272 反例）；判读=广播端未预取常驻；动作=K276/K278 预取+扩倍/整段 Gather。
