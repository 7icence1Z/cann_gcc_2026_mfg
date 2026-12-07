# sync_66 · 滚动批 D（sort/sort_zip/mishgrad/isclose/notequal/selectv1/nonmaxsuppression/argsort_zip）手册增补（不直接改 playbook 原文件）

> 来源：66 号滚动批 D，9 份独立实现，实际逐行读取约 4,800 行。行号均为各队本地行号。

## R2 死亡名单新增

- 旺仔/sort_zip 入口死循环残留（Sort_zip/op_kernel/sort.cpp:53-55）：`dataType==0 && dimension==4 && axis==-2` 分支唯一逻辑是 `while(true) printf("test\n")`，其余分支空跑无输出；全部 InitBuffer 注释（:28-48）——"host 完整 + 目录齐全"的空壳提交样本。
- 旺仔/Sort 主版编译不过的半成品（Sort/op_kernel/sort.cpp:53-66）：`__aicore__ inilne` 拼写错误、引用未声明成员 `arr`、device 代码用 std::swap；Process 空体（:67-72）。
- 摆烂队/Argsort key1/key2 排序后死循环（argsort.cpp:822、:832）：`op.Process(); while(1);`——kernel 永不退出。
- 摆烂队/Argsort key3 Process 永不执行（:843-847）：`Init` 后 `while(1)` 在 Process 之前，非末轴升序路径整条死路；即使执行也被 for(16) 重复跑 16 遍。
- 摆烂队/Argsort 运行时篡改 tiling（:839）：`cycles >= 5120 → cycles = 2000`，轴长 ≥5120 只排前 2000 个元素，输出错但能骗部分用例；InferDataType 输出 dtype 抄输入 dtype 与 OpDef 的 INT64 矛盾（host:95-100 vs :114-118）。
- 彳亍口巴/Sort int64 路径空转（sort.cpp:336-340、:426-429）：CopyIn/Gather 双双 `if constexpr (!int64)` 跳过——int64 输入未加载输出垃圾，OpDef 却注册 INT64；QueueTmp3 仅 6000 槽无守卫（:20-22、:42），cycles>6000 索引表溢出。
- 载流子/IsClose key2 假并行重写（kernel:232-257 vs host:68）：广播 kernel 完全不用 GetBlockIdx，host 却 SetBlockDim(aivNum) 多核——所有核重复写同一片 GM，写同值侥幸不脏；广播元数据补 1 分支索引惯例混用正逆序（host:95-102）。
- 昇腾算子开发/SelectV1 广播 dtype 硬编码（select_v2.cpp:12）：`KernelBroadCast<uint8_t, float>` T 固定 float——half/int32/int8 广播按 float 步长读全错；同形判定用三个 size 相等而非 shape（host:21），(2,3)vs(3,2) 误判；InferShape 抄 condition shape 当 y（host:155-160）。
- 载流子/NMS 栈上限 1000（non_max_suppression.cpp:3、:61、:68、:88）：spatial_dimension>1000 时 sorted/bad/areas 越界；y 未选中槽不写（:33、:337-342）；零面积框 IoU 除零（:283）；host printf 打印指针而非值（host:44）。
- 载流子三比较类 int32 过 float 中转（is_close.cpp:127-128、not_equal.cpp:283-284、SelectV1 int32.h:80-84）：|值|>2^24 判等——argmin 族"索引 2^24 上限"的同款红线扩散到数据比较。

## R4 案例库新增（K385-K392，编号硬分配，本批 8 条）

- K385 [彳亍口巴 sort] Sort32+MrgSort 硬件排序级联：Sort32(值+索引交错, 32 元素/趟) → MrgSort 四级 32→128→512→2048×3（sort.cpp:81-124），half/float 布局偏移差异在交错对宽度（half 1 int32/对 :92-94，float 2 float/对 :173-175），validBit=15 四路/7 三路（:88、:119），GatherMask 双抽值与索引（:126-127）。触发词：sort/argsort/topk/硬件排序/MrgSort。
- K386 [彳亍口巴 sort] 倍增恒等索引表：8 标量 SetValue 打底 + log₂ 级 Adds 自拷贝 8→16→…→4096+1904 十步构建 0..6000（sort.cpp:24-42）。触发词：索引初始化/iota/恒等索引。
- K387 [彳亍口巴 sort] 非末轴免转置三件套：DataCopyPad 跨步整行搬入（行距 interval×esz−32，:337-339）+ Gather 按 index×32 列抽取（:351）+ Scatter 列写回与 DataCopyPad 跨步写出（:405/:479、:493-498）——任意轴排序不物化转置。触发词：任意轴/跨轴/免转置/Gather 列抽取。
- K388 [从蓉 mishgrad] 雅可比闭式 10 指令：rec=1/((e^x+1)²+1) 公共因子一次产出，y=(1−2rec+4·x·e^x·(e^x+1)·rec²)·grad（mish_grad_n_d.h:119-139）；有 tanhx 路径 y=(tanh+x(1−tanh²)·e^x/(e^x+1))·grad 十指令（tanhx_n_d.h:127-145）；host OPTIONAL 输入 GetInputShape!=nullptr 选 key（host:33-38）。触发词：mish/梯度/雅可比/sigmoid 梯度/OPTIONAL 分派。
- K389 [载流子 isclose] Min 差值判等：d−min(d,thr)==0 即 close（is_close.cpp:148-158），Compare(NE,0)+Select+Cast 三连出 BOOL（:114-116）——比较类算子标准件，容差公式 |x1−x2|≤atol+rtol·|x2|。触发词：isclose/allclose/容差比较/布尔输出。
- K390 [载流子 notequal] 广播尾维折叠：host 把两输入均非广播的连续尾维合并（host:60-67），kernel d/dn1/dn2 三数组只映射真正广播维（:383-411），aivNum=1 单核兜底（host:77）。触发词：广播/broadcast/维度折叠。
- K391 [昇腾算子开发 selectv1] 布尔条件接硬件 Select 三步：bool→half Cast→CompareScalar(=1, (n+127)/128*128 掩码对齐)→VSEL_TENSOR_TENSOR_MODE（fp32.h:72-74）；int32/int8 经 half/float 往返 Select（int32.h:78-84，>2^24 精度红线在册）。触发词：select/where/条件选择/CompareScalar。
- K392 [载流子 nms] 标量贪心 NMS 骨架：每类冒泡降序（GM 比较器，:153-165）+ 高分到低分 IoU 剔除 + score_threshold 降序 break 早停（:96-98）+ 面积缓存以 0.0 为未算标记（:259-260）+ 三元组输出 (batch,cls,box)（:337-342）；LENGTH=1000 栈上限是硬约束（:3）。触发词：NMS/框剔除/IoU/贪心。

## R5 触发器新增（三段式引导）

- 写排序/argsort/top-k 时：先问"是否在硬件 Sort32/MrgSort 能力圈内"→ 查 K385 级联与 K386 倍增索引表 → 收益：6144 元素单核一轮出值+索引，免自研排序；非末轴再叠 K387 免转置三件套。
- 写含 sigmoid/tanh 的梯度算子时：先问"能否推出公共因子闭式"→ 查 K388 rec 公式与 10 指令排布 → 收益：免 Tanh/Softplus/Reciprocal 三个超越 API。
- 写容差比较（isclose/allclose）时：先问"是否直接 d≤thr 比较"→ 查 K389 Min 差值法 + BOOL 三连 → 收益：复用 Min 硬件路径，输出格式统一；int32 输入先查 2^24 红线（R2 在册）。
- 写广播二元算子时：先问"host 是否折叠了非广播尾维"→ 查 K390 折叠循环与 d/dn1/dn2 映射 → 收益：循环次数降档；警惕 IsClose key2 式假并行（R2 在册）。
- 写 select/where 时：先问"条件张量怎么接 Select"→ 查 K391 三步与掩码 128 对齐 → 收益：掩码尾位不脏；广播路径 dtype 不得硬编码（SelectV1 反面）。
- 写 NMS/贪心剔除时：先问"排序后是否利用了有序性早停"→ 查 K392 降序 break → 收益：score_threshold 过滤并入主循环；栈数组上限要显式守卫。
- 审查他人提交时：先问"kernel 入口真的在算吗"→ 查旺仔两份 Sort 空壳与摆烂队 while(1) 位置（R2 在册）→ 收益：host 完整 ≠ 实现完整，Process 前后的死循环语义完全不同。
- 写尾块收尾时：先问"用对齐长度赌 pad 还是 DataCopyPad 精确字节"→ 查彳亍口巴 sort.cpp:229-232 vs 从蓉 mish_grad_n_d.h:97-101 → 收益：无 pad GM 上不越界写。

## R11 分诊新增（症状→命令→判读→动作）

| 症状 | 命令/出处 | 判读 | 动作 |
|---|---|---|---|
| 排序算子慢 / 索引错 | 彳亍口巴 sort.cpp:81-127 | 是否标量冒泡或偏移推错 | 换 K385 级联；先核值-索引交错布局再核偏移 |
| 任意轴排序结果错 | sort.cpp:337-351/:405/:493-498 | 是否做了转置或跨步参数错 | 套 K387 三件套，DataCopyPad stride=行距−32B |
| 梯度算子指令数偏高 | mish_grad_n_d.h:119-139 | 是否重算前向再配梯度 | 推公共因子闭式（K388），10 指令内闭环 |
| 比较类输出 BOOL 格式乱 | is_close.cpp:114-116 | 是否手动逐元素 SetValue | Compare+Select+Cast 三连（K389） |
| 广播算子循环次数爆炸 | not_equal host:60-67 | 是否逐全维展开 | host 折叠非广播尾维（K390） |
| where/select 结果尾部随机 | SelectV1 fp32.h:73 | CompareScalar count 是否 128 对齐 | (n+127)/128*128；广播 dtype 不硬编码 |
| NMS 大输入崩/慢 | non_max_suppression.cpp:3/:153-165 | 栈上限 1000 + O(n²) GM 读 | 显式守卫 LENGTH；分数缓存进 UB |
| kernel"跑完"但无输出/挂死 | argsort.cpp:822/:843、旺仔 sort.cpp:53-55 | 是否 while(1)/空壳残留 | 逐 TilingKey 核对分支非空且无死循环 |
