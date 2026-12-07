# 53 · hypot 族 11 份公开实现对照注释

> 范围：S6 hypot 9 份 + hypot_zip 2 份（清单 "op":"hypot" 与 "op":"hypot_zip" 两组）。全部路径有效，无一失效。
> 核心源码实测合计 12,388 行（host+kernel+头文件，不含 checkpoint 副本），实际逐行读取约 12,300 行。
> md5sum 结果：11 份实现的 op_kernel/op_host 文件 md5 **全部互异**，无同源副本；唯一同源文件是 NoOne/ikuyo/infinity/拿了橘子跑 四队共用的 `framework/tf_plugin/tensorflow_hypot_plugin.cc`（md5 74979f1c…，官方样板插件，不属算法实现）。故 11 份全部按独立实现逐行读。
> 行号均为各仓库本地行号。

## 一、实现方式（每份一小节 + 同源对照表）

### 同源对照表

| # | 队伍 | 路径 | 行数 | md5 独立性 | 数值算法 | fp16 口径 | 广播策略 |
|---|---|---|---|---|---|---|---|
| 1 | 124 | S6/挑战性能/124/Hypot | 794 | 独立 | sqrt(x²+y²) 直算 | half 原生（未防溢出） | 物化乒乓 / 核内快路 |
| 2 | Estelle_Bright | S6/挑战性能/Estelle_Bright/Hypotlast/Hypot | 788 | 独立 | 直算 | half 原生（未防溢出） | 通用 Expand 引擎（部分空壳） |
| 3 | NSSS | S6/基础性能/NSSS/01-Hypot/Hypot | 1222 | 独立 | 直算（4 指令） | half 原生（未防溢出） | group+stride 引擎+Duplicate |
| 4 | NoOne | S6/挑战性能/NoOne/Hypot | 507 | 独立 | 直算，y² 常驻复用 | half 原生（未防溢出） | 单广播维折叠 up/mid/down |
| 5 | ikuyo | S6/挑战性能/ikuyo/Hypot | 996 | 独立 | 直算，标量 Adds | half 原生（未防溢出） | 末维标量特化/首维/中维/通用 4 路 |
| 6 | infinity | S6/挑战性能/infinity/hypot | 1231 | 独立 | 直算 | **half 升 float（防溢出）** | last-dim / not-last-dim 专类 |
| 7 | xt5 | S6/挑战性能/xt5/Hypot | 1446 | 独立 | **M=max 缩放无溢出算法** | 升 float + 缩放 | Gather 索引映射 / 行广播 / 标量 |
| 8 | 拿了橘子跑 | S6/挑战性能/拿了橘子跑/Hypot | 2026 | 独立 | 直算，switch_xy | half 原生（未防溢出） | 标量循环 / BroadCast API / startIdx 均衡 |
| 9 | 镇魂曲 | S6/挑战性能/镇魂曲/hypot | 816 | 独立 | 直算 + 0 特判 | **half 升 float（防溢出）** | stride 引擎 + 1 vs N 特化 |
| 10 | RequiescatInPace | S6/挑战性能/RequiescatInPace/Hypot_unzip/Hypot_zip | 1044 | 独立 | 直算，other² 复用 | half 原生（未防溢出） | repeat 合并 + Broadcast API |
| 11 | 摆烂队 | S6/基础性能/摆烂队/Hypot_unzip/Hypot_zip | 1518 | 独立 | 直算，Adds 倍增展开 | **half 升 float（防溢出）** | 预平方驻留 UB 跨行复用 |

---

### 1. 124/Hypot（op_kernel/hypot.cpp 582 行 + op_host 195 行）

**核心计算（L85-87，L161-166）**：
```cpp
Mul(out, input, input, _);          // out = x*x
MulAddDst(out, other, other, _);    // out += y*y（融合乘加，免一次 Add 与中间缓冲）
Sqrt(out, out, _);                  // sqrt(x²+y²)
```
- L27-99：float/half 共用模板。half 走原生 half 计算，**无溢出缩放**。
- L102-178：bf16 版：`using U=float`，L161/163 Cast 升 float、L166 `CAST_RINT` 回写。
- L180-284：`do_broadcast`：把非同形张量**物化到 workspace**（广播写满 out 形状），L196/247-256 out/workspace 指针乒乓交替，L257-258 `CrossCoreSetFlag<0,PIPE_MTE3>(0)+CrossCoreWaitFlag(0)` 做 broadcast→compute 阶段间同步。
- L286-413 `hypot_broadcast`：单广播维快路。L312-313 `swap_input_other` 使"带数据的张量"恒为 input；L385-393 行平方后用 `CopyRepeatParams{1,1,8,8}` 对数倍增复制（256B 粒度，log₂ 次铺满 tile）；L397 `FusedMulAdd(other, other, input, _)` 直接算 y²+x²广播项，L398 Sqrt。
- L548-582 入口：key 0/1/27 直算；100/101/127 先 `broadcast<T>` 物化再直算（KERNEL_TYPE_MIX_AIV_1_0 L560）；200/201/227 快路。
- **遍历翻转 trick（L52-66）**：`GetStoreAtomicConfig` 读硬件 atomic 配置位当"本次正序还是反序"标志，然后 `SetStoreAtomicConfig` 翻转——两次 kernel 调用遍历方向相反，基准迭代间 L2 缓存交替命中。
- host：L5-13 `get_canon_dims` 尾对齐 + 弹 1 维；L74-95 stype 三档（无广播=0 / 多维广播=1 / 单广播维且 low 32B 对齐=2）；L96-112 workspace 内 broadcast_offset 布局；L129 `SetTilingKey(dtype + stype*100)`；L89 low_size 非整 32B 降级为物化路径。
- 注：L70 `int _ = min(...)` 变量名 `_`，阅读时易误当废弃占位。

### 2. Estelle_Bright/Hypotlast（kernel 538 + host 230）

- KernelHypot 类（L21-167）：L34 `BLOCKLENGTH=61440/sizeof(ComputeT)`（≈60KB/缓冲）；L44-47 小 tensor 动态缩 BLOCKLENGTH 并 32B 对齐。
- 直接路径（L97-111）：`Mul(out,x,x); MulAddDst(out,y,y); Sqrt(out,out)`，**half 原生 half 算，无溢出防护**；L106 注释"文档说是不能src重叠,实际可以,不知道为啥"——in-place Mul 源重叠实测可跑（文档边界，勿外推到其它指令）。
- bf16 路径（L112-138）：升 float 计算，L130 CAST_RINT 回写。
- L152-153：`TQueBind<VECIN,VECOUT>` 把 y 的输入队列直接绑成输出队列——y 缓冲复用为 out，省一条队列与一块内存。
- 广播引擎 KernelExpand（L192-484）：以字节宽度选 int 类型（L168-175 `int_of_bytes_t`）纯搬运不计算；L250-252 多轮展开时 src/dst 在 workspace 与 dst 间乒乓；L254 `step=min(ub/inner, outer/40)`；L260-262 outer<核数时"线程下沉"直接按 outer 索引分核；L311-348 `computeExpandVec`：inner==1 用 Duplicate 填充（L320-330 int8 按 0xXXYY 交错填充、int64 拆高低 32 位 masklow/maskhigh L479-483），否则 L340-344 倍增拷贝（`MyCopy` 用 `Adds(dst,src,0)` 实现复制，L284-288）。
- 入口（L488-539）：key 0 完整直算；**key 1（只广播 x）只跑 KernelExpand 把 x 广播进 z 后什么都不算**（L509-516 计算部分全被注释）；**key 3/2 入口 assert(0)**（L496、L518）是死路。广播类用例要么输出垃圾要么直接断言。
- host：L5-53 维度规整（尾对齐、超维折叠进最高维）；L74-95 broadcast_count 与 swap 判定；L129 `SetTilingKey(dtype+stype*100)`；L160-166 workspace=5120B 头 + 每个需物化张量的 output 大小。

### 3. NSSS/01-Hypot（kernel 634 + host 529）

- 教科书官方模板风。KernelHypot（L7-116）：head/tail 核双档切分（L24-36），L87-90 `Mul(x1,x1,x1); Mul(x2,x2,x2); Add(y,x1,x2); Sqrt(y,y)`——4 指令未融合（多一条 Add、多一块输出缓冲），**half 原生计算无溢出防护**。L100-101 输出用 DataCopyPad。
- KernelHypotForBF16（L118-241）：VECCALC 两个 float 缓冲（L165-169），Cast→4 指令→L212 CAST_RINT 回写。
- KernelHypotBC（L243-411）广播：group 模型——host 把输出按"广播状态相同的连续维"切成 group，核按 group 分；L311-321 用 yStrides 分解 group 索引回各输入偏移；L352-371 CopyIn：**标量广播侧 `GetValue` 读单元素 + `Duplicate` 填满 tile**（L356-361/363-368）。L331-348 尾 tile 精确裁剪（resTileNum/invalidLenPerResTile）。
- KernelHypotBCForBFloat16（L413-595）：同结构升 float。
- host（L1-529）：L56-118 `computeTilingArgs` 完整 head/tail 对齐 tiling（512B repeat 对齐 L73-75）；L120-162 broadcastShape/getStrides（广播维 stride=0）；L313-341 裁掉尾部全 1 维；L329-357 广播组划分。全文件大量 printf（L9-24 ENABLE_PRINT 宏，默认开着）。
- 注：kernel `dataNumPerRepeat`、`isLastValidCore` 等成员算了没用（残留）。

### 4. NoOne/Hypot（kernel 300 + host 173）

- Hypot_SP（L15-134）平铺路径：L81-84 按核跨步；L88-101 DataCopyPad 进出；L118-124 `Mul;Mul;Add;Sqrt`（half 原生，无溢出防护）；L104-116 bf16 升 float。
- Hypot_CS3（L137-282）单广播维：把输出切成 (beforeBC, bcLength, lastLength)；**L222-232 循环外把广播张量那一行载入并预平方，循环体内 L251-254 只搬 data 侧并复用预平方结果**（`Add(x1, x1, x2)` 里 x2 已是 y²）——每行省一次载入+一次 Mul。bf16 版 L241-249。
- 入口 L285-300：key1=SP 平铺；key2=CS3（x2 是广播张量）；key3=CS3（swap 后 x2 是广播张量，L297-299 参数换位实现 swap）。
- host：L22-44 4 维右对齐化 dim1/dim2；L65-71 同形判 key1（totalLength≤8192 时单核）；L72-111 广播时找 diff_index 把输出折叠成 (up, middle, down) 三元组、广播输入折叠成 (up, 1, down)（L93-110）——kernel 的 (dim0,dim1,dim2) 三层循环即基于此。
- 写坏点见第四节。

### 5. ikuyo/Hypot（kernel 785 + host 177）

4 个策略类 + host 分派：
- Hypot（L14-213）通用 ND：L77-112 以 tile=末维长在 BC 空间分核，L92-97 由 indices 算两输入 offset（广播维 idx=0）；L103-111 多维进位计数器推进 indices。**末维标量广播特化**：L124-130/138 只搬 1 个元素（copyParamsScalar）；L196-200 标量值 `GetValue` → 平方 → `Adds(y,y,scalar²)`，免载入整行。half 路径 L189-205 原生算（无溢出防护）；bf16 L147-182 升 float。
- Hypot_NoBroadcast（L215-375）：256B cacheline 对齐分块（L256-257）；**L277-295 `Go()`：threshold=204800，workGm(0)&1 为奇时先算末段再算中段再算首段**（L283-290），`blockIdx==0` 收尾 `workGm(0)+=1`（L294）——两次调用遍历顺序翻转，L2 缓存交替命中。
- Hypot_FirstBroadcast（L378-522）维 0 广播：L416-422 定 scalarIdx/vecIdx；**标量行 cast+平方一次（L472-483），循环 dimBC[0] 行只搬向量侧复用**（L485-514）。
- Hypot_MidBroadcast（L525-763）维 1 广播：L581 tile=calcLastNum×lastLengthAlign；**L681-689 硬件 `Broadcast<T,2,0>` 把标量行铺成 (calcLastNum, lastLengthAlign) 面板**，整面板一次算完（L692-721），尾行单独处理（L722-753）；同样带 workGm 翻转（L600-642，threshold=307200）。
- 入口 L766-786：key1=NoBroadcast.Go、key2=Mid、key3=First、key0=通用。
- host（L1-177）：L44-57 删双 1 维；L76-94 **相邻同 broadcast 状态维合并**压 ≤4 维；L99-119 按合并后维数与位置选 key（中维广播附加条件 dimBC[2]≤5120 L106）；L113-116 末维>10000 时回退原始维度；L101-105 小 shape 动态 blockDim。

### 6. infinity/hypot（kernel 783 + host 386）

- KernelHypot（L19-138）平铺：**L56-59 half 与 bf16 一律分配 float calcBuf，L94-106 Cast→`Mul(p2,p2,p2); MulAddDst(p2,p1,p1); Sqrt`→CAST_RINT 回写——全族少数把 half 也升 float 的实现（溢出安全）**。float 路径 L107-112 三指令直算。
- KernelHypot_LastDim_BC_Input（L141-356）末维 input 广播：多行 tile（calcN 行），L243-251 DataCopyPad 多行带 dstStride 对齐（inputUbStride L173-175）；**L272-279 逐行 repeat-strided 手写 Mul/Add/Sqrt（掩码 {1,1,1,8,8,8}，硬编码 64）**；升 float 后算。
- KernelHypot_LastDim_BC_Other（L358-515）：对称版本，**入口已被注释弃用**（L777-783）。
- KernelHypot_NotLastDim_BC_Input（L517-736）非末维 input 广播：**L598-619 input 载入一次 cast+平方后常驻 UB（fp_inputLocal），循环 L620-630 每轮只搬 other**；float 标量用 `Adds(fp_inputLocal, inputLocal, 0.0)` 升位（L616）+L618 PipeBarrier。
- 入口 L739-784：key1 平铺、key2 末维广播、key4 非末维广播。
- host（L1-386）：L51-68 尾对齐 shape；L87-173 末维广播分支（ubPartDataNum 按对齐末维预算 L113）；L193-269 非末维分支；L271-328 平铺分支（ubPartNum 5/3 档 L276-280）。**写坏点见第四节（L96/L174 赋值当比较等）**。

### 7. xt5/Hypot（kernel 340 + 5 头文件 880 + host 208）——全族唯一缩放算法

- **Compute_iter（hypot.cpp L222-240）M=max 无溢出算法**：
```cpp
Abs(inputLocal, inputLocal, iterSize);
Abs(otherLocal, otherLocal, iterSize);
Max(maxLocal, inputLocal, otherLocal, iterSize);   // out = max(|x|,|y|)
Min(minLocal, inputLocal, otherLocal, iterSize);   // input = min
Div(minLocal, minLocal, maxLocal, iterSize);        // t = min/max
Mul(minLocal, minLocal, minLocal, iterSize);        // t²
Adds(minLocal, minLocal, 1.0f, iterSize);           // 1+t²
Sqrt(minLocal, minLocal, iterSize);                 // sqrt(1+t²)
Mul(outLocal, maxLocal, minLocal, iterSize);        // max*sqrt(1+(min/max)²)
```
  数学上与 sqrt(x²+y²) 恒等；x² 恒 ≤1，**float 都不会溢出，fp16 即使不升 float 也不会溢出**；9 条指令换数值稳健（代价：多了 6 条向量指令与 Div）。
- **half/bf16 一律升 float**（L204-213、sca.h L98-106）：`CAST_NONE` 升、`CAST_RINT` 回写。
- 广播三路：
  - KernelHypot_sca（hypot_sca.h L4-166）：标量慢路，L49-66 CPU `mapIndex` 逐点解坐标，L67-75 `GetValue` 逐元素填充——通用兜底但慢。
  - KernelHypot_broadcast（hypot_broadcast.h L5-163）：2D 行广播；**L66-69 other 行载入一次常驻，L71-104 循环 H 行只搬 input**；L70/84-93 `half_iterSize` 把 iterSize 对齐分成两半处理（避开 fp32 缓冲非 8 对齐回写越界）。
  - 主 kernel Gather 索引广播（hypot.cpp L97-167）：L97-132 `mapIndex` **向量化逐维解坐标**（Cast 索引→float、Div/CAST_FLOOR 取商、Mul/Sub 还原余数、乘 stride 累加）；L135-167 `CopyInBroadcast`：CreateVecIndex 生成输出索引→mapIndex 映射→L163-166 `ShiftLeft`×2/4 变字节索引→**L167 `Gather(inputLocal, srcLocal, idx, 0, iterSize)` 一步完成广播展开**；L152-160 手工 SetFlag/WaitFlag V_MTE2/MTE2_V 处理 Gather 对 srcLocal 的读写依赖。**零物化广播**。
  - hypot_broadcast_3/cols/small.h：3 维/列广播/小行变体（small 因键错位成为死码，见第四节）。
- 入口 L283-340：key1 直算、key2 通用 Gather 广播、key3 标量慢路、key4 行广播（L302-308 input/other 按需换位）、key5 列广播、**L320/L330 `TILING_KEY_IS(6)` 重复两次**。
- host（L1-208）：L28-60 维度右对齐+相邻同状态维合并（flush lambda L30-53）；L97-144 2D/3D 广播分型（行广播 W≤160K→key7，列广播→key5 并注释 L111"隐藏bug预定"，3D→key6 注释 L137"隐藏bug预定"，其余→key3 标量慢路）；L146-156 512B blockSize 分核。

### 8. 拿了橘子跑/Hypot（kernel 1552 + host 406）

- KernelHypot<T,0>（L33-137）平铺：L99-101 `Mul/MulAddDst/Sqrt` 直算，**half 原生**；L62-64 三个 GM 都 `SetL2CacheHint(CACHE_MODE_DISABLE)`（绕过 L2，纯流式）。
- KernelHypot<bfloat16_t,0> 特化（L139-253）：升 float，3 条 float 缓冲。
- **switch_xy 统一广播侧**（L262-279 等 5 处）：`xShape<yShape` 时交换两输入指针与 shape——后续所有类都假设"广播张量恒为 y"。
- MyBroadCast（L11-30）：**双 for 逐元素 `dstLocal(i,j)=srcLocal(j)` 标量循环广播**——功能正确但慢路。
- KernelHypot<T,1>（L255-412）1D 标量广播：CopyInY 只搬 1 元素（L324-331），L349-351 MyBroadCast 铺开。
- KernelHypot<T,2/3>（L415-660/661-934）末维广播 2/3 维：L460-482 GM 窗口按 `(blockOffset % xShape[0])*xLen` 定位（写法晦涩）；Compute（L525-560）向量侧整段算、ComputeB2（L562-606）双广播侧都铺开算。
- KernelHypot<T,4>（L936-1205）：**硬件 `BroadCast<T,2,0>` + lastDimStride 32B 填充对齐**（L966-969 按 float/bf16 分别算 stride）；L1109-1135 y 先 Mul 平方再 BroadCast 成面板，**tileNum 轮循环只搬 x 复用面板**；CopyInX/CopyOut 按 lastDimLength==lastDimStride 选整块/带 stride 两种搬运（L1024-1063）。
- KernelHypot<T,5>（L1207-1514）逐 1D 段调度：L1258-1275 startIdx/endIdx 全局段号均衡（每核领连续段区间，循环内 curIdx 跳过非本核段 L1391-1395）；ComputeB（L1321-1354）标量 y² 用 `Adds(z, x², yfloat²)`。
- 4 维逐层 `%` 展开（L886-909、L1147-1180、L1440-1487）。
- host（L1-406）：L28-48 needBroadcast；L50-120 mergeShape 相邻同状态维合并；L122-128 cut_1_dim；多档 former/tail tiling；L13-14 ENABLE_LOG 文件日志宏（默认关）。

### 9. 镇魂曲/hypot（kernel 652 + host 147）

- KernelHypot（L220-594）：float 直算（L420-423 `Mul;Mul;Add;Sqrt`）；**half/bf16 统一升 float**（L429-454 tmp 三缓冲）；**标量==0 特判：`hypot(x,0)=|x|` 直接 Abs，免平方加法与 Sqrt**（L264-292 y=0、L533-574 x=0，含 bf16 分支 L541-548）；标量非零时 GetValue→ToFloat→平方→Adds（L347-361/495-531）。
- launch_broadcast（L28-215）通用 stride 引擎：L36-37/54-62 parse_shape/calc_stride；L83-86 `bcast_stride = (shape==1 && z>1) ? 0 : stride`——**0 stride 表示广播维**；L89-98 is_elementwise 快判；L100-101 元素级快路整段直算；L104-145 找 mismatch 维、1 vs N 特化块（L131-145 use_special_1N_block：最内效率维上 1:N 时块长直接取 N）；L147-180 溢出防护的乘法（INT64_MAX 检查）；L182-213 flat chunk 分块：`flat_idx=blockIdx; flat_idx+=blockDim` 遍历所有 (loop_idx, chunk_idx)，L203-210 逐维分解坐标累加三输入偏移，L212 `op.Process_SingleTask`。
- Process/Process_SingleTask（L236-321/326-379）：chunksize=4096；L390-394 CopyIn 对齐到 16。
- host（L1-147）：L8-20 EncodeShape 8 维打包进 tiling；L38-51 GetEncodedShapeSize 带 uint32 溢出防护；L59-62 dt 编码；`SetBlockDim(aivNum)`（L77）；workspace 0（L81）。**AddConfig 挂了 ascend910/310p/310b/910b 四档**（L140-143，全族唯一多芯片适配）。

### 10. RequiescatInPace/Hypot_zip（kernel 912 + host 116）

- 类名 **KernelCopysign**——从同队 copysign 实现整体改造复用（跨算子移植样本）。
- mode 语义（host L53-59）：other_size==1→mode0 标量、等形→mode1 元素级、否则 mode2 广播。
- Process（L42-78）：chunksize=9728(2B)/4864(4B)（L596）；尾块 `align_to(tile,16)` 补齐计算、`tile%16` 时 CopyOutPad（L57-61）。
- **Process2（L79-271）repeat 合并**：host 侧把"other_offset 相同的连续段"合并成一个 repeat（host L809-841 循环探测 other_offset 不变就 repeat++）；kernel 侧 L105-180 **每 chunk 只载入+平方 other 一次（bLocal），循环 j<repeat 只搬 input 做 Mul+Add+Sqrt**——广播侧算力与带宽降为 1/repeat。L124-170 三 dtype 分支：bf16 升 float、float/half 原生（**half 原生无溢出防护**）。
- 小行数变体（L257-270）：`mblock=chunksize/align(size)` 时一次搬 mblock 行，Prepare2（L317-379）用 **`Broadcast<T,2,0>` 在 UB 内铺面板**，CopyInMode5 多行 DataCopyPad（L412-422）、CopyOutPad2 多行写出（L573-579）。
- ComputeMode2（L474-507）标量：`Adds(c, x², nscalar²)`；bf16 `ToFloat` L477-479。
- **workGm 翻转遍历（L629-652）**：float 且 len>threshold(204800) 且 workGm(0)%2 时，先算 `start+len-threshold` 尾段再算首段（L642-643），`blockIdx==0` 计数翻转（L652）。
- host（L1-116）：dtype/mode/shape 打包；workspace 256B 计数器（L15-19）；`SetBlockDim(aivNum)`。
- 注：mode1 时 `offsetB=start*mode`（kernel L620/626/649）——mode=1 时 offsetB=start、mode=0 时 offsetB=0，标量与元素级共用一份调度代码（省一次分派，可读性差）。

### 11. 摆烂队/Hypot_zip（kernel 1236 + host 266）

- KernelHypot（key1，L6-194）平铺：**L41-45 half 与 bf16 都升 float（QueueTmp1/2），L60-71 Cast→Mul→Mul→Add→Sqrt→CAST_RINT**——溢出安全。tileDataLenght=9728(float)/10752(2B)（L27-32）；L34-36 尾块归并；outQueueOut 深度 1（L40）。
- KernelHypotB1（key2，float 广播，L342-475）：**Adds 倍增展开驻留 UB**——L387-396 载入 input 一行→平方→`Adds(x[/16 处], x, 0)`→`Adds(x[/8], x, 0)`→`/4`→`/2` 四次自拷贝翻倍铺满 interval32；循环 L397-407 cycles 轮**只搬 other**（L410-414），Compute（L415-432）`Mul(other²)+Add(x²驻留, other²)+Sqrt`；input 缓冲 L396 EnQue→L424 DeQue→L428 再 EnQue 队列复用，末轮 Compute1（L433-450）才 FreeTensor。
- KernelHypotB1_1（key4，bf16 广播，L623-750）：同思路；tileDataLenght=13824（L648，调参值）；L667-671 input cast+平方驻留 tmp1，每行 L708-719 Cast other→Mul→Add→Sqrt→回写。
- KernelHypotB2（L902-1028）死类：**Init 里 L911-913 对未 InitBuffer 的 TBuf 直接 `Get<float>()` 再 `Add(...,1111)`——未定义行为死码**，入口 L1230-1236 已注释不会调用。
- 入口 L1174-1237：key1/2/4；key3/5 分支全注释（"无该情况" L1197/1230）。
- host（L1-266）：L30-56 广播维探测（flag=1 input 广播 / flag=0 other 广播，cycles/interval/repeat 三元组 L37-56）；L58-84 interval≤8192→key2、否则→key4（L100）；L182-203 等形分核（BLOCK_DIM=(len+31)/32 封顶 40，L184-186）；**L20-28 注释块自曝曾故意埋雷"使第一个样例错"（inputNum==2048 时砍半）现已被注释**。注释尸体约 700 行（L197-341/476-622/752-900/1029-1167 四大块）。

---

## 二、好在哪里（可学）

**124**
- L85-87 `Mul+MulAddDst+Sqrt` 三指令融合链：省一次 Add 指令和一块中间缓冲，是本族最省的直算写法。
- L385-393 行平方后 `CopyRepeatParams{1,1,8,8}` 对数倍增复制：log₂ 次拷贝铺满 tile，比逐行复制快一个量级。
- L96-112 workspace 布局按需分配（不需要物化的输入 offset=-1 不占空间）。
- L52-66 用硬件 atomic 配置位当遍历方向标志——零成本传递状态。

**Estelle_Bright**
- L153 `TQueBind<VECIN,VECOUT>` 把输入队列绑成输出队列：y 缓冲复用为 out，UB 省一块。
- L340-344 倍增拷贝 + L284-288 用 `Adds(dst,src,0)` 当 memcpy：指令复用代替专用拷贝。
- L320-330 int8 广播按 0xXXYY 交错 Duplicate、int64 拆高低 32 位双 Duplicate：位级填充思路。

**NSSS**
- L356-368 标量广播 `GetValue`+`Duplicate`：广播侧零带宽（1 元素读）。
- L56-118 `computeTilingArgs` 的 512B repeat 对齐 tiling 推导可当通用模板。
- L331-348 尾 tile 精确裁剪（resTileNum/invalidLenPerResTile）思路干净。

**NoOne**
- L222-232 广播行预平方常驻 UB、循环体只搬 data 侧：单广播维最省方案之一。
- L293-299 参数换位实现输入 swap，kernel 零改动。

**ikuyo**
- L124-138 末维标量广播只搬 1 元素 + `Adds(y,y,scalar²)`：末维广播最优路径。
- L681-689 硬件 `Broadcast<T,2,0>` 铺面板一次算整面板。
- L77-112 通用 ND stride 索引 + L103-111 进位计数器：任意广播形状兜底。
- L277-294/L600-642 workGm 奇偶翻转遍历（threshold 两段跳）：基准迭代间 L2 交替命中。

**infinity**
- L56-59/L94-106 half 与 bf16 统一升 float：全族溢出安全的少数派。
- L598-619 非末维广播 input 载入一次 cast+平方常驻，循环只搬 other。
- L243-251 多行 DataCopyPad 带 dstStride 对齐搬运。

**xt5**
- L222-240 M=max 缩放算法：全族唯一无溢出无下溢的数学实现。
- L97-167 向量化 mapIndex + Gather 零物化广播：任意 ND 广播不落 workspace。
- L152-160 手工事件对处理 Gather 读写依赖。
- hypot_broadcast.h L66-104 行广播 other 常驻 UB 跨 H 行复用。

**拿了橘子跑**
- L966-969/L1024-1063 lastDimStride 32B 填充对齐 + 双路搬运（整块/带 stride 自动选）。
- L1109-1135 y² 先乘再 BroadCast 成面板、tile 循环复用。
- L1258-1275 startIdx/endIdx 全局段号均衡：不均 tile 的负载均衡通用解。

**镇魂曲**
- L264-292/L533-574 标量 0 特判 `hypot(x,0)=|x|`：白赚一条指令链的省略。
- L28-215 stride 引擎 + L131-145 1 vs N 特化块 + L195-213 flat chunk 分块：最通用的广播框架之一。
- host L38-51 形状乘法溢出防护。

**RequiescatInPace_zip**
- L105-180 other² 每 chunk 平方一次、repeat 行复用；host L809-841 连续同 offset 段合并成 repeat：广播场景算力 1/N。
- L629-652 workGm 翻转 + 先尾后头两段执行。
- L596 chunksize 按 dtype 分档（9728/4864）贴 UB 上限。

**摆烂队_zip**
- L387-396 **Adds 倍增展开**（/16→/8→/4→/2 四次自拷贝翻倍）：把广播侧输入带宽压到 1/N，全族独一份的展开手法。
- L424-428 input 队列 EnQue/DeQue 复用跨行驻留。
- L41-45/L60-71 half 升 float，口径安全。

---

## 三、不容易想到的（需要注意）

1. **124 L52-66 / ikuyo L283-294 / RIP L632-652 的"翻转遍历"**：评测框架反复跑同一 kernel，正向遍历第二趟会全命中 L2（首趟写入的残留），反向遍历反而全 miss。三家用 workspace 计数器（ikuyo/RIP）或硬件 atomic 位（124）让相邻两趟方向相反，首趟冷、次趟热的差异被抹平。拷贝这个 trick 时注意：ikuyo 的 threshold 分段（先末段→中段→首段）保证每段都有一次"反向"。
2. **Estelle_Bright L106 "Mul 源重叠实测可以"**：文档说 Mul 不能 src/dst 重叠，实测 `Mul(x,x,x)` 正常——但这属于未定义行为边界，换指令/换芯片版本可能翻车，学思路不学结论。
3. **镇魂曲 L83-86 stride=0 表达广播**：广播维 stride 置 0 后，坐标分解公式天然退化，无需 if 分支——比每维判 1 的写法干净。
4. **xt5 L152-160 Gather 前的手工事件对**：Gather 的索引向量由向量算出来、源数据由 MTE2 搬进来，两条流水需 V_MTE2→MTE2_V 成对同步才能保证 srcLocal 就绪；队列自动同步管不到这种"算出来的地址"依赖。
5. **124/镇魂曲/ikuyo 的标量路径都先 GetValue 到标量寄存器再走 Muls/Adds**：标量广播不要把 1 元素 DataCopy 进 UB 再 Mul，直接标量算好喂 `Adds(y, y, scalar²)` 少一次往返。
6. **摆烂队_zip L396/L424/L428 队列复用**：input 缓冲 EnQue→DeQue→再 EnQue 让同一块 UB 跨 cycles 轮驻留，最后一轮才 FreeTensor——队列深度 2 下这么玩必须精确数 En/De 配对，数错即死锁。
7. **124 L196/247-256 workspace 乒乓**：多次广播展开时输出/源在 out 与 workspace 间交替，靠 broadcast_count 奇偶决定方向——比固定"广播到 workspace 再算"省一次回写。
8. **xt5 hypot_broadcast.h L70 half_iterSize 分半**：fp16 升 fp32 后缓冲按 8 元素对齐，iterSize 不对齐时直接一段算会越界读写 fp32 缓冲；拆成对齐前半+余数后半两段。
9. **124 host L129 `SetTilingKey(dtype + stype*100)`**：dtype 枚举值直接当键（float=0/half=1/bf16=27），键值同时编码类型与路径两维信息。
10. **镇魂曲 host L140-143 四芯片 AddConfig**：同一份 kernel 声明适配 910/310p/310b/910b——竞赛只跑 910b，但工程化写法值得留。

---

## 四、容易想错的

### 4.1 这份代码自己写坏的地方（反面实证）

| # | 位置 | 问题 |
|---|---|---|
| 1 | xt5 hypot.cpp L320/L330 | `TILING_KEY_IS(6)` **连续两个分支编号相同**：broadcast_small 永远不会被选中（死码） |
| 2 | xt5 host L104 ↔ kernel L283-340 | host 行广播小 W 时 `SetTilingKey(7)`，**kernel 根本没有 case 7**——该场景下 kernel 什么都不执行，输出是垃圾。host/kernel 键集合不一致 |
| 3 | xt5 host L111/L137 | 注释原文"隐藏bug预定"：作者**故意**在列广播/3D 广播路径埋雷（赛事反作弊/防抄机制），读代码时不能默认注释与行为一致 |
| 4 | Estelle_Bright L509-516 | key1（需广播 x 的用例）：广播 x 到 z 之后**计算部分整体被注释**，直接返回——输出是未初始化的 z，空壳提交 |
| 5 | Estelle_Bright L496/L518 | key3/key2 入口 `assert(0)`：真机 release 下 assert 可能不生效，走到这里行为未定义 |
| 6 | 摆烂队_zip L911-913 | KernelHypotB2::Init 对**未 InitBuffer 的 TBuf** `Get<float>()` 再 `Add(...,1111)`——未定义行为；幸而该类入口被注释（L1230-1236），但死码带雷极易被后人复活 |
| 7 | infinity host L96/L174 | `if ((inputShape[1] != outShape[1]) && (inputShape[1] = 1) && ...)`：**第二个条件是 `=` 赋值不是 `==`**——每次进分支都会把 inputShape[1] 强写为 1，后续 tiling 全错；编译器警告被无视 |
| 8 | infinity host L266-267 | `tiling.SaveToBuffer` 连续调用两次（复制粘贴残留，第二次白做） |
| 9 | infinity L280/L665/L681 vs L299 | half 回写用 `CAST_NONE`、bf16 用 `CAST_RINT`——**float→half 舍入模式不一致**，同值输入两类型结果可能差 1ulp |
| 10 | NoOne host L126-131 / ikuyo host L134 / NSSS host L486 / infinity host L346 / 摆烂队 host L223 | InferShape 一律 `*y_shape = *x1_shape`：**other 比 input 大时输出 shape 推导错误**（评测框架若校验输出 shape 即失败；这些队靠评测不校验存活） |
| 11 | NoOne host L113-116 | tiling 里 printf 三行调试输出（无宏开关），每次 tiling 调用都打 |
| 12 | 拿了橘子跑 L11-30 | MyBroadCast 双 for 逐元素赋值广播：每元素一次标量访存，比行复制慢 1-2 个数量级（用作兜底可，主路径不可） |
| 13 | 摆烂队_zip 注释尸体 ~700 行（L197-341/476-622/752-900/1029-1167）、RIP 注释尸体（L91-104/272-301 等）、拿了橘子跑旧类残骸 | 大量旧实现留尸，且 RIP 的 MSB_MASK 常量（L3-4）与 Prepare 死码对应 copysign 位运算残留——**照抄会带进无关逻辑** |
| 14 | 摆烂队_zip host L20-28 | 注释自曝曾故意埋雷（"使第一个样例错" inputNum==2048 砍半），现已注释——说明这批代码里注释≠安全 |
| 15 | xt5 Compute_iter L228-239（缩放算法通病） | **x=y=0 时 max=0 → Div 0/0=NaN → 输出 NaN，而 hypot(0,0)=0**。缩放算法没有 0 特判（只在"标量==0"时有 Abs 特判，向量里出现 0 照样 NaN）。镇魂曲/摆烂队直算不受此影响 |

### 4.2 读者容易踩的坑（与写坏无关，是理解/复现陷阱）

1. **fp16 溢出边界**：half 最大 65504，x=88 时 x²=7744 尚可、x=300 时 x²=90000 **已溢出为 inf**，sqrt(inf)=inf。看 124 L85-87 这种三指令直算时会以为"这就是标准写法"，其实 half 下 |x|>~65472（两输入平方和上限）即全错。**7/11 份有此问题**（见 4.3 清单）。
2. **"bf16 升 float ≠ half 升 float"**：全族 9 份 hypot 里 8 份都记得给 bf16 升 float（bf16 尾数太少乘法精度崩），但**只把 half 原生算**——惯性是"half 是原生支持类型就不用升"，实际 sqrt(x²+y²) 的平方和动态范围远超 half。
3. **缩放算法不是免费午餐**：xt5 9 条指令 vs 直算 3 条，且引入 0/0→NaN（4.1-15）；评测数据只要含 (0,0) 元素，缩放版反而 WA。选算法前先看数据分布。
4. **MulAddDst 的累加语义**：`MulAddDst(c, a, b, n)` 是 `c += a*b` 不是 `c = a*b`——所以 124 L85-87 必须先 `Mul(out, x, x)` 把 out 初始化为 x²，漏了第一步结果全错。
5. **TILING_KEY 双侧核对**：host SetTilingKey 的键值集合与 kernel TILING_KEY_IS 的分支集合必须逐个对上（xt5 key7、摆烂队 key3/5 都是键错位/缺 case 的实例）；`TILING_KEY_IS(6)` 写两次编译器不报错。
6. **`==` 手滑成 `=`**：infinity host L96/L174 是真实案例，`if (a && (b = 1) && c)` 合法且必有副作用；读这类代码先扫赋值表达式。
7. **CAST_NONE 与 CAST_RINT 的方向差异**：升位（低→高）CAST_NONE 无损；降位（float→half/bf16）必须 CAST_RINT 才是四舍五入，infinity 两处 half 回写用 CAST_NONE 是隐患。
8. **队列复用型优化要数 En/De 配对**（摆烂队_zip L396/L424/L428）：复制这类"驻留 UB"写法时，BUFFER_NUM、循环内 EnQue/DeQue/FreeTensor 次数要逐一对账，差一次即卡死或越界。
9. **workGm 翻转依赖 workspace 初值**：ikuyo/RIP 的奇偶翻转要求 workspace 起始为 0 且每次调用只有 blockIdx==0 写一次——并发跑多流或多算子共用 workspace 时计数器会被污染。
10. **注释≠安全**：xt5"隐藏bug预定"、摆烂队"使第一个样例错"都是作者主动埋雷；Estelle_Bright 被注释掉的 Compute 恰恰是唯一能跑广播的路径。

### 4.3 fp16 溢出处理缺失清单（本族核心反面）

| 实现 | half 计算口径 | 是否防溢出 | 证据行号 |
|---|---|---|---|
| 124 | half 原生 x²+y² | **缺失**（\|x\|>~255 时 x² 溢出，sqrt(inf)=inf） | op_kernel L85-87 |
| Estelle_Bright | half 原生 | **缺失** | L106-111 |
| NSSS | half 原生 | **缺失** | L87-90 |
| NoOne | half 原生 | **缺失** | L118-124、L251-254 |
| ikuyo | half 原生（4 个类全部） | **缺失** | L191-205、L355-367、L482-508、L679-715 等 |
| infinity | half 升 float | 安全 | L56-59、L94-106、L263-280 |
| xt5 | half 升 float + 缩放 | 安全（但 0/0→NaN） | L204-213、L222-240 |
| 拿了橘子跑 | half 原生 | **缺失** | L99-101、L366-369、L552-555、L1347-1349 |
| 镇魂曲 | half 升 float | 安全 | L429-454 |
| RequiescatInPace_zip | half 原生 | **缺失** | L460-472、L544-556 |
| 摆烂队_zip | half 升 float | 安全 | L41-45、L60-71 |

结论：**7/11 份在 half 上直接算 x²+y² 不防溢出**；防溢出的正确姿势只有两种——升 float（infinity/镇魂曲/摆烂队/xt5）或 M=max 缩放（xt5，且需补 0 特判）。

---

## 五、横向对比表 + 与我方可迁移清单

### 5.1 横向对比

| 维度 | 124 | Estelle | NSSS | NoOne | ikuyo | infinity | xt5 | 橘子跑 | 镇魂曲 | RIP_zip | 摆烂_zip |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 数值算法 | 直算 | 直算 | 直算 | 直算 | 直算 | 直算 | **缩放** | 直算 | 直算+0特判 | 直算 | 直算 |
| fp16 溢出 | ✗ | ✗ | ✗ | ✗ | ✗ | ✓ | ✓ | ✗ | ✓ | ✗ | ✓ |
| bf16 升 float | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| MulAddDst 融合 | ✓ | ✓ | ✗(4指令) | ✗ | ✓(部分) | ✓ | ✗ | ✓ | ✗ | ✗ | ✗ |
| 广播：标量特化 | 快路 | ✗ | Duplicate | ✓ | ✓(最优) | ✓ | ✓ | ✓ | ✓+0特判 | ✓ | ✓ |
| 广播：零物化 | 快路 | ✗ | stride | 折叠 | stride/面板 | 专类 | **Gather** | 面板 | stride引擎 | UB面板 | **Adds倍增** |
| 广播侧预计算复用 | ✓(行平方) | ✗ | ✗ | ✓(行) | ✓(标量/首维) | ✓(非末维) | ✓(行) | ✓(面板) | ✗ | ✓(chunk) | ✓(驻留) |
| 翻转遍历(L2) | ✓(硬件位) | ✗ | ✗ | ✗ | ✓(workGm) | ✗ | ✗ | ✗ | ✗ | ✓ | ✗ |
| 输出shape推导 | ✓ | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✓(失败拒算) | ✗ | ✗ |
| 死码/空壳 | 无 | **key1空壳** | 无 | 无 | 无 | 弃用类 | **key7无case** | 无 | 无 | 注释尸 | **B2带雷** |
| 芯片配置 | 910b | 910b | 910b | 910b | 910b | 910b | 910b | 910b | **4芯片** | 910b | 910b |

### 5.2 与我方可迁移清单

1. **M=max 缩放模板（xt5 L222-240）+ 0 特判补丁（学镇魂曲 L264-292）**：任何 sqrt(平方和) 族（hypot/hypotgrad/范数类）先套缩放再补 `max==0 → Abs` 特判；或直接升 float（更便宜）。二选一的判据：数据范围已知且 ≤fp32 安全→升 float；未知→缩放。
2. **half 一律升 float 口径（infinity L56-59/摆烂队 L41-45）**：平方和类运算的 half 原生计算写进我们的 checklist 作为禁手；升 float 代价是 2 倍 UB 与 2 条 Cast，换 |x| 全域正确。
3. **标量广播三件套（ikuyo L124-138 + 镇魂曲 L264-292 + NoOne L222-232）**：只搬 1 元素→标量平方→Adds；标量为 0 再省成 Abs。
4. **广播侧预平方驻留（摆烂队_zip Adds 倍增展开 L387-396 / RIP chunk 级复用 L105-180）**：repeat 行共享同一广播行的场景，广播侧算一次平方驻留 UB，input 带宽降 1/N。
5. **MulAddDst 融合链（124 L85-87）**：c=x²+y² 型表达式统一写成 `Mul(c,x,x); MulAddDst(c,y,y);`。
6. **翻转遍历（ikuyo L277-294，workGm 计数器版最易移植）**：评测反复跑同一用例时白赚 L2 命中；注意 workspace 独占 256B。
7. **相邻同状态维合并（ikuyo host L76-94 / 橘子跑 mergeShape L50-120）**：先把 shape 压到 ≤4 维再做广播分型，减少分型分支数。
8. **InferShape 必须按广播结果推导**：以 NoOne/ikuyo 等 5 份的 `*y_shape=*x1_shape` 为反面，输出 shape 用 max 逐维推导（124 host L143-152 是正确写法）。
9. **TILING_KEY 双侧一致性检查**：提交前 grep host 的 SetTilingKey 集合与 kernel 的 TILING_KEY_IS 集合 diff（xt5 key7 反例）。
10. **禁手清单**：MulAddDst 忘初始化、float→half 用 CAST_NONE、未 InitBuffer 就 Get、`==` 写成 `=`、host/kernel 键错位——全部有本族实证。
