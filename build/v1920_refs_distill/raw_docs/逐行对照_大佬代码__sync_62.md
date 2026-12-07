# sync_62 · linspace/expand/replpad2d/splineconv/solve/lstsq 六小族产出的手册增补（不直接改 playbook 原文件）

> 来源：62 号（linspace 4 + expand 4 + replicationpad2d 1 + splineconv 5 + solve 5 + lstsq 4，共 23 份独立实现，实际逐行读取约 14,300 行）。每条一行，行号均为各队本地行号。

## R2 死亡名单新增

- TITR/LinSpace int8+uint8 stop 读错：kernel L110 与 L128 `fp32X2 = static_cast<float>(tmp1hf(0))` 应为 `tmp2hf`——stop 写成 start，step=(start−start)/(num−1)=0，整序列恒为 start；两分支同错为复制粘贴改漏，host L59 `aivNum=1` 还把 L60-61 算好的分核参数变死配置。
- grip_lab/LinSpace 连写比较死分支：host L38 `dt == dt == ge::DT_BF16` 实际是 `(dt==dt)==2` 恒假，bf16 档 NUM=6 静默失效；kernel L25-27 三个 1 元素输入 GlobalBuffer 全 `+startPointer` 偏移，多核时标量输入读错位；host L46-53 double 输入被 host 读值截成 float 塞 tiling。
- 逻格创新/LinSpace key900 漏执行体：kernel L518-519 TILING_KEY_IS(900) 分支 `op.Init(...)` 后没有 `op.Process()`——num_axes==1 场景 Init 完直接返回，输出区未写；host L70-100 为 8 个特化类算的全套分块 tiling 参数 kernel 一概不读（死 tiling）。
- 逻格创新/Expand 尾块参数无守卫：expand_vertical.h L34 `stride_loop=stride/tilelength` 无下限约束，tilelength>stride 时主数据循环不跑只剩 tail；L58-64 int64/bool 尾块标量循环内每元素重复 GetValue 同址。
- Estelle_Bright/Expand 潜伏类型截断：kernel L182 `uint8_t tmp = (filled+31)/32*32` 把元素数塞进 8 位，filled>255 截断（当前 UB 预算下未触发，属潜伏雷）；host L16-23 `data_sz *= dim` 未做溢出校验。
- xju_aodebiao/solve 步长魔数硬绑布局：kernel L92 `col.GetValue((i-j)*8)` 以 8 元素步长读列块，隐含 p=16 行距成立——`DataCopyExtParams{n-j,4,(p-1)*4}` 的 p 改成其他值即静默读错列（tiling 里 p 可变，属未兑现的隐式契约）。
- 载流子/ReplicationPad2d 乘 1.0 搬运与单核依赖：kernel L228/L241/L252 `Muls(yLocal, xLocal, DTYPE_X(1.0f))` 靠乘 1 做跨 dtype 转换（语义依赖框架标量提升）；host L50 SetBlockDim(1) 全单核，channel 大时无扩展路径；优化路径门槛 `x_h%4==0 && numel<32768`（L58）之外的 shape 全落逐行+标量 SetValue 慢路。
- njust_njust666/solve workspace 魔数协议不可移植：L5698-5703 用 0x53474a46("SGJF")/0x4e324952("IR2N") 裸魔数在 workspace 传链式回退状态——跨核共享控制流靠裸魔数，workspace 复用冲突时静默走错分支（可读性/可移植性双杀）。

## R4 案例库新增（K353-K360，编号硬分配）

- K353 [xju/splineconv] GM 原子聚合三件套：`SetAtomicAdd<float>` 消息向量+度数标量双原子加（kernel L570-611）→ `SyncAll` → `DataCacheCleanAndInvalid<float, ENTIRE_DATA_CACHE>`（L69-70）→ 分核 FinalizeNodes 归一（L639-674）；单核小图走 `localAggregate_ = GetBlockNum()==1 && n*stride<=4096` UB 全驻留快路（L119-120）。触发词：scatter 聚合/原子加/跨核可见性。
- K354 [载流子/ReplPad2d] 跨行抽列+UB 多行复制+行距批量下发三式：`DataCopyExtParams{x_h, 16*esz, (x_w-16)*esz}` 一次抽最左/右 16 列（L277-281）；`Muls(yLocal[i*x_w], xLocal, 1.0, x_w)` UB 内叠 ptop/pbottom 行（L240-252）；`DataCopyExtParams{行数, blockLen, 0, dstStride}` 一次多行散布写出（L258-269）。触发词：pad 边界/列采样/行复制。
- K355 [njust/solve] Brcb+MulAddDst 全列消元 + active 位掩码主元：`Muls(coef,-1)→Brcb 广播→MulAddDst(mat,broad,row,{1,0,1,RP/8,1,0})` 一指令消全列（L121-124）；hit 配套 `active[0]&=~(1ULL<<pivot)` 位掩码域消元（hit L146）+ 主元门限启发（hit L189-201，候选位型< pThresh 才全列归约）+ vgather/vbrcb intrinsic 直写（hit L29-45）。触发词：Gauss-Jordan/矩阵消元/主元搜索。
- K356 [XDU+ceprei+xju solve] fp32 补偿算术全家桶：TwoSum/Dekker Product/Newton Divide 三件套（XDU linalg_lstsq.cpp L53-90，VolatileRounding/NoContractRounding 双策略模板）+ 4097 拆位残差（njust L128-146）+ Kahan 只加长求和层纪律（ceprei L584-597 注释）。触发词：fp64 模拟/长累加/补偿求和。
- K357 [XDU/lstsq] 快冷双路径+核型分级：`__attribute__((noinline))` 冷路径抽离（XDU L122-156）+ `TryTask` 返回值门控（L198-220）+ `KERNEL_TASK_TYPE(阈值, MIX_*)` 按 key 换核型（L298-301）+ QR 统一域设备侧判定 `QrUniformDomain→QrCubeDecision(accepted)→Process/Fallback`（L159-196）。触发词：快路回退/I-cache/核型选择。
- K358 [gcw/lstsq] host 计划器范式：Plan 结构集中 shape 推断（L134-177）/workspace 三档预算（L107-132）/溢出守卫 require+1GiB（L27-42）/输出 shape 复核 validate_tile_outputs（L285-303）/`GetTilingData<TemplateTilingData>()` 直取结构体（L349-350）；p8_panel 判定触发 batch×8 分核（L341-345）。触发词：host 复杂 tiling/workspace 预算/异常校验。
- K359 [NJPJI+ruby0451] 权重缓存+裁剪框架钩子：NJPJI `numBasis*wElems≤64KB 启用 UB 缓存+index 变了才 DMA`（kernel L82-87/L159-166）+ 整块输出替代逐边 DMA（L220-228 注释自证）；ruby0451 小 AIV 模式条件替换 SetSysWorkspaceForce/set_ffts_base_addr/icache_preload 三钩子（linalg_solve.cpp L102-131），jnu 同法（L73-82）。触发词：权重复用/框架固定开销/小算子瘦身。
- K360 [把题做队+Estelle+ruby0451] expand 广播三路线与批量 DMA 上限：4095 行顶格 DataCopyPad+dstStride 行距展开（把题做队 expand.h L104-137）；dst↔workspace 乒乓多轮展开（Estelle kernel L88-106）+ int8 位型 Duplicate/int64 掩码填充（L175-185）；全向量化主元式 ORDER_VALUE_INDEX 归约（ruby0451 dispatch L36-50）供 pivot/argmax 类复用。触发词：广播展开/批量 DMA/乒乓缓冲。

## R5 触发器新增（三段式引导）

- 见到多核 scatter-reduce（图算子/散点聚合/histogram）→ 想到 SetAtomicAdd + SyncAll + DataCacheCleanAndInvalid 三件套（K353）→ 下次照 xju splineconv L570-611 抄，禁 UB 聚合+CrossCore 归并树硬凑；单核小图先判 localAggregate UB 驻留快路。
- 见到 pad/列采样/边界复制 → 想到 DataCopyExtParams{行数,抽取宽,源行距} 跨行抽列（K354）→ 下次照载流子 L277-281 抄，禁逐行循环搬边界。
- 见到矩阵分解/消元类 → 想到 Brcb 广播+MulAddDst 单指令全列消元（K355）→ 下次配 active 位掩码域+主元门限启发，禁标量双重循环消元。
- 见到 fp32 长累加精度不足 → 想到 TwoSum/Dekker/4097 拆位三选一（K356）→ 下次按"短链选 Kahan（只加长求和层）、链式选 4097 拆位、除法还要精度选 Newton Divide"；禁全程双精度结构体重算。
- 见到"TryXxx 失败才走全量"结构 → 想到 noinline 冷路径+TryTask 返回值+KERNEL_TASK_TYPE 阈值分级（K357）→ 下次照 XDU L122-156/L298-301 抄，禁把回退分支留在热函数体内。
- 见到 host tiling 超 100 行 → 想到 Plan 计划器+require 校验链+GetTilingData 直取（K358）→ 下次照 gcw lstsq_plan.h 重构，禁散落式 if-else 无守卫。
- 见到 weight-stationary/查表复用 → 想到 UB 缓存+index 变了才 DMA（K359）→ 下次照 NJPJI L82-87 抄并配"整块输出替代逐次 DMA"；小算子再加 ruby0451 三钩子裁剪。
- 见到 expand/tile/重复填充 → 想到 4095 行顶格批量 DataCopyPad 与 dst/workspace 乒乓两路线（K360）→ 下次按"单维重复选顶格批量、多维多轮选乒乓"，blockCount 上限 4096 减 1 写 4095 尾批单发。

## R11 分诊表新增（症状→命令→判读→动作）

- 症状：整条序列输出恒等于 start/端点异常 → 命令：grep `fp32X2\|stop` 看消元/步长变量赋值链 → 判读：stop 读成 start（TITR L110/L128 型复制粘贴改漏）或 key 分支漏执行体（逻格 key900 型）→ 动作：修变量；每个 TILING_KEY_IS 分支 grep 确认有 Process/执行体。
- 症状：bf16/某 dtype 走错精度档或结果档位不对 → 命令：检查 dtype 分派表达式是否链式比较 `a == a == b` → 判读：`(a==a)==DT` 恒假死分支（grip_lab L38 型），静默落 else 档 → 动作：逐支独立比较；dtype 分派写完用每个 dtype 代入验一遍。
- 症状：多核下标量输入读出乱值、单核正常 → 命令：grep GlobalBuffer SetGlobalBuffer 的偏移参数 → 判读：1 元素广播输入被核号偏移（grip_lab L25-27 型）→ 动作：输出侧偏移与标量输入侧偏移分开写；标量输入一律 SetGlobalBuffer(ptr, 1) 零偏移。
- 症状：原子聚合结果部分旧值/跨核读到脏数据 → 命令：检查 SetAtomicAdd 之后有无 SyncAll+DataCacheCleanAndInvalid → 判读：原子写后直接读缺 Cache 一致化（xju L69-70 是正解）→ 动作：补 `DataCacheCleanAndInvalid<T, CacheLine::…>`，数据量大选 ENTIRE。
- 症状：权重行块 DMA 后列间串味/越界 → 命令：检查 DataCopyExtParams.dstStride 计算与 DataCopyPadExtParams 右补数 → 判读：dstStride 单位是 32B 块不是字节（ceprei L465-470/xju L99-101 都是除以 32），pad 数按向量粒度 8 元素补 → 动作：`(rowStride*esz - roundedRowBytes)/32` 写法 + 按 dtype 补对应零值。
- 症状：奇异矩阵/零主元导致除零 → 命令：grep `diagonal==0\|d==0` 与 Trap/哨兵 → 判读：两派处置（xju Trap() 直接炸 vs hit 1e30 哨兵+回退链 vs njust 数据定向 Gate）→ 动作：评测环境选哨兵+回退（K357），Trap 只适合快速失败调试。
- 症状：lstsq 残差输出形状不符/写空输出崩溃 → 命令：grep residuals 判空与 LSTSQ_SQUARE_RESIDUAL flag → 判读：方阵特化档 residuals=nullptr（qunzhongjia L1829 注释）或 shape{0}（gcw L174）→ 动作：kernel 写 residuals 前判 tiling flag 或判空；host 按 m>n||flag 决定输出存在性。
- 症状：solve/lstsq 选型犹豫 LU vs QR vs 求逆 → 命令：查族内先例 → 判读：solve 5 家全 LU/GJ（极小规模 GJ[AI] 求逆），lstsq 4 家全 Householder QR（方阵退化才 BlockLu）→ 动作：solve 用 LU+列主元+精化（xju 模板），lstsq 用 QR 一条龙（qunzhongjia RunTile26/27 模板）；lstsq≠solve+pinv 拼装。
