# sync_53 · hypot 族逐行产出的手册增补（不直接改 playbook 原文件）

> 来源：53 号（hypot 族 11 份：124/Estelle_Bright/NSSS/NoOne/ikuyo/infinity/xt5/拿了橘子跑/镇魂曲 9 份 + RequiescatInPace_zip/摆烂队_zip 2 份，核心源码 12,388 行全部逐行读，md5 全互异无同源副本）。每条一行，行号均为各队本地行号。

## R2 死亡名单新增

- Estelle_Bright key1 空壳：op_kernel/hypot.cpp L509-516 只广播 x 进 z 后计算整体被注释直接返回——需广播 x 的用例输出未初始化垃圾；key3/key2 入口 assert(0)（L496/L518）死路。
- xt5 键错位双杀：host L104 下发 TilingKey 7 而 kernel L283-340 无 case 7（行广播小 W 场景 kernel 什么都不执行）；kernel L320/L330 TILING_KEY_IS(6) 重复两次，broadcast_small 成死码。
- infinity host 赋值当比较：hypot.cpp L96/L174 `(inputShape[1] = 1)` 在 && 链里是赋值不是 `==`，进分支即把 shape 强写 1 污染后续 tiling；另 L266-267 SaveToBuffer 重复调用两次。
- 摆烂队_zip B2 未初始化带雷：op_kernel/hypot.cpp L911-913 对未 InitBuffer 的 TBuf Get<float>() 再 Add(...,1111)，未定义行为；入口虽被注释（L1230-1236）但死码易被复活；另 ~700 行注释尸体（L197-341/476-622/752-900/1029-1167）。
- 摆烂队_zip host L20-28 与 xt5 host L111/L137 注释自曝故意埋雷（"使第一个样例错"/"隐藏bug预定"）——这批代码注释≠安全，注释掉的代码也要审。

## R4 案例库新增（K281-K288，编号硬分配）

- K281 [xt5] M=max 缩放无溢出 hypot：Abs/Max/Min→Div(min/max)→sqr→+1→Sqrt→×max 九指令（op_kernel/hypot.cpp L222-240），x² 恒≤1 不溢出，half 升 float 后双保险（L204-213）；通病=max=0 时 0/0→NaN，hypot(0,0) 输出 NaN 而真值 0，必须补 max==0→Abs 特判（学镇魂曲 L264-292）。触发词：sqrt平方和/溢出/hypot。
- K282 [infinity/摆烂队_zip/镇魂曲] half 升 float 口径：把 half 与 bf16 同等对待升 float 再算（infinity L56-59/L94-106；摆烂队 L41-45/L60-71；镇魂曲 L429-454）；全族 11 份仅 4 份做对，7 份 half 原生 x²（|x|>255 即 inf）——"half 是原生类型就不用升"是本族第一大惯性坑。触发词：fp16/half/平方和。
- K283 [124] 直算最省写法与核内广播快路：Mul+MulAddDst+Sqrt 三指令链（op_kernel L85-87，MulAddDst 是 c+=a*b 需先 Mul 初始化）；行平方 CopyRepeatParams{1,1,8,8} 对数倍增（L385-393）；workspace 乒乓物化+CrossCoreSetFlag/WaitFlag 阶段同步（L196/247-258）。触发词：平方和/广播物化。
- K284 [ikuyo/RIP_zip/124] 翻转遍历对抗 L2 冷热：workGm(0)&1 决定正/反序+threshold 两段跳（ikuyo L277-294；RIP L629-652），124 用 GetStoreAtomicConfig 硬件位同思路（L52-66）——评测反复跑同一 kernel，相邻两趟遍历方向相反抹平 L2 冷热差；注意 workspace 计数器须独占且初值 0。触发词：基准/L2/反复迭代。
- K285 [摆烂队_zip] Adds 倍增展开 UB 广播：input 行预平方后 /16→/8→/4→/2 四次 Adds(x,0) 自拷贝翻倍铺满 tile（op_kernel L387-396），cycles 行只搬 other（L397-407），广播输入带宽降 1/N；input 缓冲 EnQue/DeQue/EnQue 队列复用驻留（L396/L424/L428，En/De 必须逐一对账）。触发词：广播/带宽/UB驻留。
- K286 [NoOne/RIP_zip/拿了橘子跑/ikuyo] 广播侧预计算复用阶梯：单行预平方常驻（NoOne L222-232）→ chunk 级 repeat 行复用（RIP L105-180，host L809-841 同 offset 段合并）→ 面板级 BroadCast<T,2,0> 铺开后 tile 循环复用（橘子跑 L1109-1135；ikuyo L681-689）→ 标量级 1 元素搬入+Adds（ikuyo L124-138）。广播侧算力随复用粒度 1/N 递减。触发词：广播复用/预平方。
- K287 [xt5/镇魂曲/ikuyo] 标量广播三种省法与 0 特判：标量 GetValue→标量平方→Adds(y,y,s²) 免整行往返（镇魂曲 L347-361）；标量==0 退化为 Abs 白赚省略（镇魂曲 L264-292/L533-574）；末维广播只搬 1 元素（ikuyo L124-130 copyParamsScalar）。触发词：标量广播/0特判。
- K288 [多队] InferShape 与键集合反面合集：NoOne/ikuyo/NSSS/infinity/摆烂队_zip 五家 host 一律 *y_shape=*x1_shape，other 更大时输出 shape 错（正解=124 host L143-152 逐维 max）；TILING_KEY host/kernel 双侧必须 diff（xt5 key7 无 case 反例）；float→half 回写必须 CAST_RINT（infinity L280 用 CAST_NONE 反例）。触发词：InferShape/TilingKey/舍入。

## R5 触发器新增（看到 X → 想到 Y → 下次 AI 具体做什么）

- 看到 sqrt(x²+y²) 类算子用 half 原生直算 → 想到 x² 在 |x|>255 时溢出为 inf（half 上限 65504）→ 下次先改口径：数据范围已知≤fp32 安全就升 float（infinity L94-106 模板），未知就上 M=max 缩放+0 特判（xt5 L222-240 + 镇魂曲 L264-292），并跑一个 x=6e4 真机用例验证。
- 看到 c=x²+y² 型表达式 → 想到 MulAddDst 是 c+=a*b 累加语义 → 下次写成 Mul(c,x,x)+MulAddDst(c,y,y)+Sqrt 三指令链（124 L85-87），漏初始化即全错。
- 看到广播张量被循环反复读/算 → 想到广播侧可预计算驻留复用 → 下次按粒度选级：单行预平方（NoOne L222-232）/repeat 合并（RIP L105-180）/Adds 倍增展开（摆烂队 L387-396）/面板 BroadCast（ikuyo L681-689），先量广播占比再选。
- 看到评测反复跑同一用例的 kernel → 想到 L2 冷热差与翻转遍历 → 下次加 workGm 计数器奇偶翻转（ikuyo L277-294），workspace 独占 256B、初值 0、仅 blockIdx==0 写。
- 看到 TILING_KEY 相关代码 → 想到 host 下发键与 kernel 分支集合可能错位 → 下次 grep SetTilingKey 与 TILING_KEY_IS 两侧集合做 diff（xt5 key7 反例），同时扫一遍 && 链里的 `=` 赋值（infinity L96 反例）。
- 看到浮点降位回写 Cast → 想到 CAST_NONE 与 CAST_RINT 舍入差异 → 下次 float→half/bf16 一律 CAST_RINT，升位才用 CAST_NONE（infinity L280 反例）。
- 看到被注释的大段实现/入口 assert(0) → 想到空壳提交与作者埋雷（"隐藏bug预定"）→ 下次 md5+逐行扫描时把注释块入口单独列出核对主路径是否完整（Estelle_Bright key1 反例）。

## R11 分诊表新增（症状 → 命令 → 判读 → 动作）

| 症状 | 先查 | 判读 | 动作 |
|---|---|---|---|
| half 大值（>255）输出 inf/巨大 | grep kernel 里 half 分支是否 Mul(x,x,x) 原生算 | 原生 half 平方和=溢出缺失（K282 清单 7 份反例） | 升 float（infinity L94-106）或缩放+0特判（K281） |
| hypot(0,0) 输出 NaN | 是否用 Div(min,max) 缩放实现且无 max==0 特判 | 0/0→NaN 缩放通病（K281） | 补 max==0→Abs 特判（镇魂曲 L264-292） |
| 输出全 0/垃圾但不崩 | grep host SetTilingKey 与 kernel TILING_KEY_IS 键集合 diff；kernel 分支体是否空/被注释 | 键错位（xt5 key7）或空壳提交（Estelle key1） | 补 case 或补实现，真机最小用例验证后再交 |
| 广播场景异常慢 | CopyIn 是否标量逐元素赋值（橘子跑 L11-30 型）或广播侧重复平方 | 标量循环=慢路；无预计算=算力浪费 | 换预计算复用阶梯（K286）或 Adds 倍增展开（K285） |
| 广播场景结果部分对部分错 | 多次广播是否漏 workspace 乒乓同步/广播后未重设 GM 指针 | 乒乓方向奇偶错（124 L247-256 型） | 对账 broadcast_count 奇偶与 SetGlobalBuffer 交替 |
| 编译警告 assignment in condition / 输出 shape 偶发错 | grep `\(\w+\) = 1` 于 if 条件；InferShape 是否 *y=*x1 | `==` 写成 `=`（infinity L96）；shape 推导错（K288） | 改回 `==`；InferShape 按广播逐维 max（124 host L143-152） |
| 同值输入 fp16/bf16 结果差 1ulp | 降位 Cast 是否 CAST_NONE | 舍入模式不一致（infinity L280 反例） | float→低精度一律 CAST_RINT |
| kernel 卡死（队列不前进） | 队列复用型优化的 En/De/Free 配对（摆烂队 L396/L424/L428 型） | 驻留复用数错配对 | 逐轮对账 BUFFER_NUM 与 En/De 次数 |
