# 61 · fresnelcos 与 fractionalmaxpool3d 族逐行对照注释

> 范围：fresnelcos 4 份（S5 基础性能，2,340 行）+ fractionalmaxpool3d 3 份（S6 挑战性能，2,237 行）+ fractionalmaxpool3d_zip 1 份（S6 摆烂队，2,613 行）+ fractionalmaxpool3dgrad 4 份（S6 挑战性能，1,676 行），合计 12 个提交 / 约 8,866 行。
> 方法：CRLF 归一后 md5 聚类——12 份跨作者实现 md5 全互异，**无跨仓库同源副本**；摆烂队 zip 内 `.ipynb_checkpoints/` 3 个文件 diff --strip-trailing-cr 判为 DIFF 未并入（仅 notebook 缓存，主体以正本为准）。全部路径有效，0 失效。实际逐行读取约 6,450 行（单次 Read ≤900）。

---

## 一、实现方式（每份一小节，行号=各文件本地行号）

### 1.1 fresnelcos 共同底座（先看这个，四家同一张系数表）

四家全是 **Cephes/fdlibm `fresnl` 移植**，C(x)=∫₀ˣcos(πt²/2)dt，无 NPU 现成指令，全靠多项式拼：

- **小区间**（|x|² < 2.5625）：C(x) ≈ x·CN(x⁴)/CD(x⁴)，CN 6 项 / CD 7 项有理逼近（Tangefly fresnel_cos.cpp:262-268）。
- **大 x 渐近展开**：C(x) = 1/2 + [f·sin(θ) − g·cos(θ)]/(πx)，θ=πx²/2，t=1/(πx²)，f=1−t²·FN(t²)/FD(t²)，g=t·GN(t²)/GD(t²)（FN 10 项 / FD 11 / GN 11 / GD 12，Tangefly :280-313）。
- **超大门限 36974**：1/(πx) 项在 fp32 下消失，直接短路输出 0.5（Tangefly :252、U :255 无此项、经常帮助跷家人 :121-127）。
- **奇函数符号**：C(−x)=−C(x)，按符号分支取反。
- 需要 sin/cos（渐近项里 θ 可达数千 rad）→ 各家自造：Tangefly 2π 归约+泰勒、U 压缩到 ±π/4+象限翻转泰勒、彳亍口巴 官方 sin 多项式内联、经常帮助跷家人 CORDIC。

### 1.2 Tangefly/03-FresnelCos（host 188 行 + tiling.h 17 + kernel 695 = 900）

- host fresnel_cos.cpp:30-56 `computeSingleTilingArgs`：`max_tile_block_num = ubSize/dataNum/BUFFER_NUM/BLOCK_SIZE`（L34，dataNum=7 即 7 个 fp32 中间缓冲），再按 **256B repeat 对齐取整**（L36-38 `repeatBytes=256`，注释"保证 256 字节对齐，为了 512 字节对齐搬运效果最佳"）。
- host :101-127 按 dtype 设 TilingKey 0/1/2（fp32 / fp16 / bf16），每分支 `ub_size -= 8192` 留余量；L144 `SetBlockDim(1)` 单核。
- kernel :7-334 `KernelFresnelCos<float>`：10 个 TBuf 中间缓冲（L30-39）。
  - :100 `length` 向上取整到 dataNumPerRepeat（=256/sizeof），配合 CompareScalar 的 256B 对齐要求。
  - :102-108 `Adds(y,x,0)` 留符号副本 + `Abs(x)`；:105-106 **区间与渐近两条路都全量算**，之后用掩码三连 Select 挑（:115-122）。渐近永远算有点亏，但省了分支发散。
  - :112-117 技巧：`Mul(temp4,x,x)` 后 CompareScalar(x²<2.5625)；**`Or(uint16Tmp2,uint16Tmp2,uint16Tmp3,2*length)` 把"x>36974"与"x²≥2.5625"两张 uint8 掩码按 uint16 视角 Or 合并**（L117），再 Select(L118)。
  - :138-153 `Polevl`（首项 Duplicate）与 `P1evl`（首项 Adds(x,c0)）霍纳，注释明确"要求 res != data_x"。
  - :200-211 `ReduceToPi`：x/(2π)→CAST_ROUND 取整→×2π→Sub，完成 2π 归约；:214-237 自带 5 项泰勒 Sin/Cos（SIN_CONST/COS_CONST 9 项存表 L314-333）。
  - :336-677 `KernelFresnelCosForHalf<T1,T2>`：half/bf16 **全程升 fp32 算**（L359 buffer 全按 sizeof(T2)=float 开，L426 `Cast(temp11,x,CAST_NONE)`），回写时 half 用 CAST_ROUND、bf16 用 CAST_RINT（L459-465）——bf16 特意选 RINT（就近舍偶）。
- 反面：L269-278 COEF_SN/COEF_SD 全套系数 + SN_COUNT/SD_COUNT 定义后**全文件未使用**（移植残留）；L117 Or 的结果 uint16Tmp2 后续未被读取，纯烧一条指令；host L7 `ENABLE_PRINT 1` 默认开 printf。

### 1.3 U/FresnelCos（host 120 + tiling.h 13 + kernel 279 = 412）

- host :27 `bytes_per_element_in_ub = 58`（注释里算过 70 的版本又改小），:30 `block_size = ubSize*0.8/58`；:39-47 按 fp32 8 对齐 / half 16 对齐；:76 SetBlockDim(1)。
- kernel :6-272 `KernelFresnelCos_Fast`：
  - :96-110 符号三值构造：GT 掩码选 +1、LT 掩码选 −1、都不到选 0，`Add(sign, sign, ones)` 得 ±1/0——**比比较-取反少一次 Select**。
  - :112-113 x²<2.5625 掩码；:115-123 区间分支 Polevl/P1evl（:169-184，注释"正确的霍纳法则……c_0 是高阶"）。
  - :126-160 渐近分支：`Reciprocal(z, z)`（L133）比 Tangefly 的 Div(1,x) 快；f=1−z²·FN/FD（L139-142）；角度 z=πx²/2 交给 `FastSin`（L152-153）。
  - :211-251 `FastSin(sin,cos,angle)`：`n=floor(z·(2/π)+0.5)`（L218-220），**j = n − floor(n/4)·4 压到 0..3**（L221-228），`z −= n·π/2` 归约到 ±π/4，然后 TaylorSin/TaylorCos（:187-208，仅 3 项 sin / 2 项 cos——归约后区间小所以够），最后 **8 连 CompareScalar+Select 按象限 j 翻转符号拼 sin/cos**（L243-250）。
  - :162-163 `Select(dst,mask,y_itv,y_asy)` + `Mul(dst,dst,sign)`：符号后乘。
- 反面：L256 `THRESHOLD_PI = 3.1415926535f`（截断到 11 位有效数字，注释里还留过更早版本）；L68-70、73 fp32 分支 `DataCopy(compute_buffer, xLocal,...)`→算→`DataCopy(yLocal, compute_buffer,...)` 多两次 UB 内拷贝；L167 注释 "[最终修复] 修正多项式计算的循环顺序" ——说明曾经霍纳方向写反翻车过。

### 1.4 彳亍口巴/FresnelCos（host 75 + tiling.h 9 + kernel 126 + genericFresnelCos.h 46 + genericFresnelAsymp.h 157 + sinCompute.h 61 = 474）

- host :16-20 直接写死 tileDataLenght：fp32=6912、half=6144（6912×7×4B≈193KB 贴 UB 上限）；:21 `(inputLength+31)/32*32/inputBytes` 32B 对齐；:32 SetBlockDim(1)；host :46-51 补了别家缺的 InferDataType。
- kernel fresnel_cos.cpp:52-99：**一个 QueueTmp 大缓冲按 7/9 份切片复用**（L55-64 `tmp[tmpDataLenght*k]`），省掉 10 个 TBuf 声明。
  - half/bf16 符号：L88-89 `ShiftRight(u16, x, 15)` → `ShiftLeft(…,15)` 得到 0x8000/0 的符号掩码值，算完正的 C(|x|) 后 **L98 `Or(yLocal, yLocal, sign)` 直接把符号位 Or 进结果**——零算术开销注入符号，全族最巧。
  - float 符号：L67-74 CompareScalar+Muls(−1)+Select 常规路。
  - **阈值改 1.6**（L69/92 `CompareScalar(…, 1.6, LT)`），不是 Cephes 的 2.5625——区间范围缩小、渐近域扩大。
- genericFresnelCos.h:16-45：**霍纳完全手工展开**（CN 5 轮 Mul+Adds / CD 6 轮逐行写死），零循环开销，代价是 100+ 行纯指令体。
- genericFresnelAsymp.h:50-156：同样全展开；**cos 用 sin(θ+π/2) 复用同一个 SinCompute**（L147-149：先算 sin(tmp1+π/2) 即 cos，再算 sin(tmp1)）；L150 `Muls(src, src, PI)` 原地改写输入。
- sinCompute.h：官方 Sin 算子风格的分段多项式（SinRound 2π 归约 L43-50、SinSignCompute 象限符号 L17-27、4 系数多项式 L28-42），系数抄自 CANN 内部实现（SIN_PI_FOR_X_TODIV=0.31830987… L8）。
- 反面：1.6 阈值下区间有理逼近的精度余量只剩 Cephes 保证的一部分（Cephes 2.5625 是配套误差界选的）；渐近分支无 >36974 短路，x 很大时 θ=πx²/2 巨大，SinCompute 只做一次 2π 归约，精度随 x 增长崩坏（half 域 x≈65504 时 θ≈6.7e9）——赌测试集 x 范围小。

### 1.5 经常帮助跷家人/FresnelCos（host 97 + tiling.h 13 + kernel 413 = 523）

- host :6 `BLOCK_SIZE=256`、:8 `TENSOR_NUM=27`（27 个中间缓冲的 UB 记账），:43 `SetBlockDim(coreNum)`——**多核但 kernel 无 GetBlockIdx 偏移**（见反面）。
- kernel :82-194 Compute 三分支：
  - :109-116 区间分支，`Select(ans_all, mask, tmp, 0, VSEL_TENSOR_SCALAR_MODE)` + 用 maskfloat 张量（mask 处写 1 其余 0，L116）当**分支命中计数器**。
  - :120-128 超大分支（>36974）：只算首项 `sin(πx²/2)/(π·|x|) + 0.5`（L122-126）；再用 maskfloat2 计数，L129 `Add(maskfloat, maskfloat, maskfloat2)` ——**两个命中计数相加，补集就是"其他"分支掩码**（L139 `CompareScalar(mask, maskfloat, 0, EQ)`），不用第三张比较表。
  - :133-175 渐近分支：f=1−u²·FN/FD（L150-155）、g=t·GN/GD（L157-160）；**cos 用 sin(π(0.5−x²/2)) 复用同一个 CORDIC**（L165-168：input=−x²/2+0.5 后再调 cordic_sinpi）。
  - :181-187 符号：GT 选 +1 否则 −1，`Mul(ans_all, ans_all, maskfloat)`。
- :266-335 `cordic_sinpi`：**向量 CORDIC**——先 2π 归约（L275-279）→ >π 补 −2π（L281-284）→ 负值翻正记 sign（L286-289）→ >π/2 翻转补 π（L291-297）→ 12 轮 `d=±1` 旋转迭代（L311-332，`shift` 从 2^−1 到 2^−12，ATAN_TABLE 32 项 L230-263 只用前 12），K=0.60725293 预乘（L307）。
- 反面：host :43 多核 + kernel 零 block_idx → 所有核算同一份全量数据、重复写同值（不报错纯浪费）；ATAN_TABLE 后 20 项死数据；Process :61-63 tail 判定 `i==tileNum-1` 但 tailDataNum 可能为 0（host L24-28 已兜底减 loopCount，尚自洽）；kernel :44-45 xBuf/yBuf/zBuf/x_nextBuf 等 7 个缓冲声明后从未使用。

### 1.6 HustAga/FractionalMaxPool3D（host 144 + tiling.h 17 + kernel 556 = 717）

- host :26-47 属性解析（kernel_size 单值广播、output_size 缺省时用 output_ratio）；:59-63 **按输出元素数 big/small core 均分**；:72-75 return_indices 决定 TilingKey 1/2；:76 `SetBlockDim(useCoreNum)`。
- kernel :5-244 `BruteForce`（无索引）/ :246-536 `BruteForce_With_Indices`：
  - :54-59 / :297-302 **预生成 3D 核偏移表 off[p]=(i*stride+j*W+k)*sizeof(T)**（stride 按 32B 对齐上取整），供 Gather 用。
  - :64-68 一次 `DataCopyPad(in, x1Gm[inputIdx], copyParams1)`，copyParams1 = **2D 搬运：kernelSize[0] 行 × (W·KH) 字节，行间 srcGap=(H−KH)·W·sizeof**（L68）——把 (T,H) 两个方向的整个窗口条带一次搬进 UB，此后该 (batch,plane) 沿 W 滑窗**不再重新搬内存**。
  - :75-88 懒坐标解码：维护 outputW 递增，只有 `(outputW+1)%outputSize[2]==0` 时才重新除模解码 batch/plane/outputT/outputH（条带耗尽才搬下一条）；:89-98 interval 表按 (batch,plane) 缓存进 BT/BH/BW 三个 LocalTensor（**每个 batch-plane 只算一遍 outputSize 个 get_intervals**）。
  - :106 `Gather(bin, in, off, poolW.GetValue(outputW)*sizeof(T), count)`——**Gather 常量偏移+每元素变偏移**，从条带里按 W 窗口抽 count 个元素。
  - :107 `ReduceMax<T>(bin, bin, bin, count, true)`——**第四参 true 让硬件顺带把 argmax 索引写进 bin[1]**；:352-372 16 位类型索引藏在低 16 位（`*reinterpret_cast<uint16_t*>(&maxIndex)`），按 K 维展开还原 (t,h,w) 加窗口基址。
  - :172-175 bf16：Gather 后 Cast fp32 再 ReduceMax（bf16 直接归约有坑），`ToBfloat16(in_f.GetValue(0))` 回写。
  - :184-216 `get_intervals`：`floor((i+u)·α) − floor(u·α)`，α=(D−k)/(out−1)，**末位钉死 D−k**（L186）；half 用 32 元素向量指令算一次标量除法（L195-208）；bf16 用 `get()` 每步 CAST_RINT 回 bf16 模拟 CPU 数值（L212-213、:229-236）。
- 反面：host InferShape :86-92 `*y_shape = *x1_shape` 输出 shape 抄输入（输出明明是 N,C,oT,oH,oW）——靠框架兜底；`uint32_t batch, plane, …, outputW = -1;`（L71）一行混合初始化可读性差且依赖无符号回绕。

### 1.7 NoOne/FractionalMaxPool3D（host 156 + tiling.h 21 + kernel 220 = 397）

- host :24-45 从 random_sample 形状反推 N,C（3 维/2 维两派）；:44-59 output_size 首元素非 0 才用，否则 ratio×输入并钳到 ≥1；:60-62 **再钳到 ≤(T−TK+1)**（别家没有）；host :47-50、61 残留 printf（"AdaptivePool debug print"——从别的算子抄来忘删）。
- kernel :107-199 `Process`：**纯标量 GM 直读直写，一条 UB 流水都没有**（half/bf16 只为 get_intervals 开 32B 小缓冲）。
  - :115-123 分核：unitLen 按 64/sizeof 对齐上取整（L117，保证切点 32B 对齐），start≥loopCount 直接 return。
  - :129-138 除模解码 (to,ho,wo)；:140-150 get_intervals 后 `poolT = min(poolT, T−TK); poolT = max(poolT, 0)` 双向钳位（别家用"末位钉死"实现，这里用显式钳位）。
  - :159-192 三重循环标量比较：`if(value > ans || value != value)`（L185）——**NaN 主动传播**（NaN 比较为 false、!= 自己为 true → NaN 必成为新 max），对齐 PyTorch max 语义；init 标志位省一次首元素特判。
  - :52-101 get_intervals：fp32 直接标量算（:102-105）；half 用 32 元素向量 Div/Add/Mul 算（:52-63）；bf16 **每一步 Cast RINT 回 bf16 再算下一步**（:65-100，把 CPU bf16 逐操作舍入学到位）。
- 反面：全标量实现是性能下限（但基础性能赛能过线）；host InferShape 同样 `*y=*x`（:98-104）；两个 `if constexpr` 分支条件互不排斥时（half/bf16 都不命中）无返回值路径。

### 1.8 拿了橘子跑/FractionalMaxPool3D（host 248 + tiling.h 29 + kernel 798 = 1075）

- host :102-113 **outputT/H/W 直接读 GetOutputShape(0)**（框架已算好输出形状，省得自己按 ratio 算）；:120-137 按 N*C 切 big/small core（former/tail 模板）；:15-21 `calcStep` 只是把 wStep=oW 填一下（TODO 注释残留）；InferShape :192-198 故意什么都不做（`// *z_shape = *x1_shape; //TODO:`）。
- kernel 两份模板类 `<T,0>` 带索引（:15-415）/`<T,1>` 不带（:417-777），**约 800 行近乎逐行重复**（只差 Compare/Select 维护索引段）。
  - :134-219 `generate_intervals`：**整条 W 序列向量化生成**——`CreateVecIndex` 造 0..out−1 → Adds(u) → Muls(α) → `Cast(TRUNC)` 得 floor((i+u)·α) → `Adds(sequence, sL2, −trunc(u·α))`（标量 nrma）→ 末位 SetValue 钉 D−k（L217）。bf16/half 派生每步 Cast RINT 回低精度（:138-199）。
  - :239-242 **sequenceW 预乘 2（half/bf16）或 4（fp32）成字节偏移表 sequenceWmulst**，供 Gather 的变偏移张量直接用。
  - :295-371 `Process3D`：对每个输出 (t,h) 行，初值 Duplicate −inf（bf16/fp32 用 0xff800000、half 用 0xfc00 位型直接灌，:332-344）；对窗口内每条输入行 `CopyInX(整行 W)` → `Compute`：
  - :267-289 `Compute`：`Gather(gatherLocal, inLocal, sequenceWmulst, j*sizeof(T), outputW)`——**每元素自己的 W 窗口起点不一样（分数偏移），一条 Gather 带 per-lane 变偏移解决**；随后 `Compare(mask, out, gather, LT)` + `Max(out, out, gather)` + `Adds(newIdx, sequenceW, offset+j)` + `Select(idx, mask, newIdx, idx)`——**Max 与 argmax 用同一张比较掩码同步维护**；bf16 派生先 Cast fp32 在 fp32 域 Max（:268-277）。
  - 索引输出：窗口内相对索引，直接是输入平面内偏移。
- 反面：−inf 初值 + Max ⇒ **NaN 不传播**（NaN 参与比较恒 false，输不出来；NoOne :185 是传播派，语义两派打架）；两份 800 行模板类是复制粘贴地雷（改一处忘另一处）；host `#define BUFFER_NUM 2` 与 kernel 重复定义。

### 1.9 摆烂队/FractionalMaxPool3D_zip（host 137 + tiling.h 20 + kernel 1172 = 1329）

- host :14-33 N/C 解析（4 维把 N=C、5 维 N=n*c 合并，与其他家不同——**把 NC 当一个维度**）；:69 `SetBlockDim(40)` 硬编码 910B 满核。
- kernel 四个类：float 无索引（:7-250）、float 带索引（:251-493）、half（:494-762）、bf16（:763-1081），入口按 DTYPE_OUT + return_indices 选（:1141-1171，`// 1 half / 2 float return_indices …` 注释即选型表）。
  - **H 方向先压**：CopyIn 一次 `DataCopyPad{kernelSize[1] 行, W 字节}`（:190-194），Compute0/1 把 KH 条行 `Max` 折成 1 行（:202-206），KT 层每来一条 T 行再折（:215-218）——先把 (T,H) 二维窗口折成一条 W 向量。
  - **W 方向打包归约**：:135-143 为每个 wo 造 8 连槽 Gather 偏移表 tmp6（`(w_start+j)*4`），:162 `Gather(tmp1, tmp2, tmp6, 0, outW*8)` 把每输出槽的窗口复制成 8 元素组；:164 **`BlockReduceMax(outLocal, tmp1, (outW+7)/8, mask, 1, 1, 8)`**——mask 用 uint64 位型 `0x0707…`（每字节低 3 位）按 kernelSize[2] 换档（:79-91 switch 1..8），只放行窗口内有效槽，一次指令完成每组 8→1 归约。half/bf16 用 16 对齐（in2_size_max :526/:795）+ mask 双 uint64（:554-566/:823-835）。
  - fp32 带索引：:415-421 `CreateVecIndex` 造全局元素索引，窗口内 Compare(GE)+Select 维护 argmax 索引（:419-427/:446-447），最后标量扫 8 槽取 max 与索引（:375-392）。
  - half/bf16 的 stride/interval 全程模拟半精度（fp32 除完 Cast RINT 回 half 再用，:569-581/:838-850）。
  - 双层切核：half/bf16 `nStart=N*(BlockIdx/10)/4; hoStart=outH*(BlockIdx%10)/10`（:583-587）——**40 核拆成 4×10 二维网格**，硬编码 910B 拓扑。
  - :1100-1127 一整段被注释的阈值调参记录（`if(out_size>256) √` / `<8) 3 √` / `N>=40) x`）——作者实测哪个类在哪个 shape 档赢，比任何文档都真实。
- 反面：half/bf16 类**完全没有 indices 队列**（:494-762/:763-1081 只有 outQueueOut）——half/bf16 + return_indices=true 用例静默丢索引输出；fp32 带索引 :379 `int indices;` 声明未初始化，依赖窗口内至少一个 `temp > max` 成立（全 NaN 窗口读未定义值）；InferShape 同样 `*y=*x`（:79-85）。

### 1.10 fractionalmaxpool3dgrad 共同语义

out[flatten(indices[j])] += grad_output[j]。三个坑：①输出要清零；②窗口重叠 → 同一输入位置可能被多个输出命中，必须累加不能覆盖；③bf16 原子加/精度受限。

### 1.11 HustAga/FractionalMaxPool3DGrad（host 120 + tiling.h 16 + kernel 107 = 243）

- host :33-36 **bf16 特判按输入元素数切核**（`if(dt==DT_BF16) batch_sz = inputSize…`，因为 bf16 走"按目标地址分核"路径），fp32/half 按输出元素数切；:51-54 workspace = 256×核数 + 系统 workspace。
- kernel :5-97：
  - :31-33 **core0 独占清零 yGm**（`InitGlobalMemory`），:33 所有核清 workGm，:39-41 `SyncAll(workGm, work)` 用 workspace 里的 int32 数组做**手写跨核屏障**（标准 SyncAll 之外的自管版本）。
  - fp32/half 路径 :44-62：每核按输出下标扫自己那段，`indice = x3Gm.GetValue(i)` 读索引 → `SetAtomicAdd<T>()` + **单元素 DataCopyPad 散射**（:58-60）→ `SetAtomicNone()`。窗口重叠由原子加兜底。
  - bf16 路径 :66-87：**按目标地址分核**——每核扫全部 n·c·s2 个输出，`if(indice >= globalBufferIndex && indice < globalBufferIndex+processNum)` 才提交（:69），每个输入位置只被一个核写 → 不需要 bf16 原子（代价：每核全量扫 O(核数×s2) 读）。
- 反面：bf16 路径每核全量扫索引，读放大 = 核数倍；`workGm.SetGlobalBuffer(workspace, 320)` 硬编码 320（40 核×8B），核数变了就崩。

### 1.12 NoOne/FractionalMaxPool3DGrad（host 138 + tiling.h 17 + kernel 174 = 329）

- kernel :42-96 `Process`：**按 N*C 通道分核**（:54 `for(i=coreId; i<loopCount1; i+=coreNum)`）——每核独占整通道，天然无竞争。
  - 每通道先 `InitGlobalMemory` 清零自己那段（:57-68）；**bf16 清零用 `GlobalTensor<half>` 别名写 0**（:66-68 outGmHalf）——bf16 与 half 位布局相同，绕开 bf16 清零接口缺失。
  - 标量 RMW：`outGm.SetValue(index2, outGm.GetValue(index2) + goGm.GetValue(index))`（:73）；half 升 fp32 加再回 half（:76）；**bf16 用 16 元素小缓冲 Duplicate+Cast(RINT) 模拟 CPU bf16 累加**（:84-90，注释掉的三行是直接的 ToBfloat16 加法——调试痕迹）。
- :98-152 `FastProcess`：按输出元素分核的快版本，**注释自曝 "fast but 存在误差"**（:97）且从未被调用——作者知道自己写出了竞争/精度问题，留着当标本。
- 反面：host :47-50、61 两处 printf 残留进提交版；FastProcess 死码 55 行。

### 1.13 xt5/FractionalMaxPool3DGrad（host 149 + tiling.h 21 + kernel 155 + bf16.h 146 + bf16_high.h 176 = 647）

- host :39-68 按 grad 输出元素数切块（512B 粒度 :63），fp32/fp16 TilingKey=1、bf16 TilingKey=2 且 aivNum 32（:58-60，"8 核一组，NC 分 5 组"注释）；host :84-86 std::cout 残留。
- kernel 入口 :141-155：**TilingKey 1（fp32/fp16）分支 `return;` 直接空跑**——float/half 输出既不清零也不写，半精度/单精度用例输出未初始化；`return` 后面 6 行完整实现是弃用尸体。
- bf16 类 bf16.h（实际生效）：
  - :88-115 core0 清零全部输出（int16 视角 Duplicate 0，:97-113）→ `SyncAll()`（:116，内建无 workspace 版）。
  - :117-125 每核循环全部 N*C 通道 × 自己分到的 grad 段；:66 `Adds(indicesLocal, indicesLocal, block_offset)` 向量加基址；:73-75 越界索引 continue 防御；**:76 `if((index & 31) == GetBlockIdx())` 按目标地址低 5 位分核**——每个输入位置只被一个核提交，无需跨核原子；:78-80 `SetAtomicAdd<bf16>()` + `DataCopy(outGm[index], outLocal, 16)`（outLocal 是 Duplicate 0 的 16 元素、仅槽 0 放 grad，:59-64/77）——**"1 个有效 + 15 个零"的原子加**，凑 DataCopy 最小粒度。
  - 代价：每核全量读 grad_output+indices（读放大 32 倍），换"零 bf16 原子竞争"。
- bf16_high.h（**存在但未接线**）：fp32 workspace 中转——CastInFp32（:80-100）把 grad 升 fp32 存 workspace → InitZeroFp32（:101-116）→ fp32 域原子散射（:62-75）→ SyncAll → CastOut16 CAST_RINT 回 bf16（:117-137）。高精度版比直加版多两次全量搬运 + 一次大 SyncAll，作者权衡后弃用。
- 反面：fp32/fp16 路径被 `return` 掐死是全库本族最大反面——正确性都没保住，靠 bf16 用例撑成绩；bf16.h :16 `size = blockSize` 无视 tiling 分块参数（:18-24 注释掉的才是原分块逻辑），`outGm.SetGlobalBuffer(…, size)` 的 size 与实际要写的 inputBlockSize 不一致，纯靠 GM 地址不越界兜底。

### 1.14 拿了橘子跑/FractionalMaxPool3DGrad（host 196 + tiling.h 23 + kernel 188 = 407）

- host :16-29 `find_former_len`：**按 32B 对齐反推每核该拿几个 NC**（`while(block_byte%2==0 && a<64) a*=2`，a=64/a），主流程 :69-73 仍用通用 big/small 切（对齐修正版 :83-90 被注释弃用）。
- kernel :104-150：
  - :114 `outGmMemSetZero(自己 NC 段)`：16K 元素为一块，Duplicate 0 → DataCopyPad 分块清零（:76-102）；bf16 用 uint16 视角 Duplicate（:85-88）。
  - :127-149 标量散射：对每个 grad 元素 `index=indicesGm(thw); index+=iPlaneBase;` → bf16 派生 fp32 RMW + `Cast(CAST_RINT)` 回写（:135-143），fp32/half 直接加（:144-148）。
  - 无原子：核间按 NC 独占，核内串行 RMW。
- 反面：RMW 是 GM 读-改-写三步非原子，**依赖"每核独占 NC"这个前提才正确**——谁复用这段代码时改了切核方式（比如按输出切）就会静默丢加；`SetZero()`（:66-75，逐元素 ToBfloat16 清零）整函数死码被 Process :106 注释掉；host :5 `#define BUFFER_NUM 2` 重复定义两遍（:3/:5）。

---

## 二、好在哪里（可学）

1. **Tangefly :115-122**：区间/渐近/符号三段全用 `Duplicate 初值 + Select` 网格化，无一个标量 if——把控制流全部向量化成掩码流的教科书写法。
2. **Tangefly :117**：Compare 产生的 uint8 掩码可以 reinterpret 成 uint16 用 `Or` 合并两张条件——掩码即位图，可直接做布尔代数。
3. **U :96-110**：符号三值（+1/0/−1）用两次 Compare+Select+Add 拼出，最后一次 `Mul` 收尾——比"比较后分支取反"少一半指令。
4. **U :211-251**：sin/cos 归约到 ±π/4 后用 **j=n−floor(n/4)·4 象限查表翻转**，泰勒只要 3/2 项——归约半径决定泰勒阶数，先压区间再省级数。
5. **彳亍口巴 :88-98**：half/bf16 符号位用 ShiftRight(15)+ShiftLeft(15) 造掩码、算完后 `Or` 注入——半精度符号处理零浮点开销。
6. **彳亍口巴 genericFresnelCos.h / genericFresnelAsymp.h**：热路径霍纳完全手工展开，零循环、零分支——超越函数每元素要跑几十条 Mul/Add，循环开销占比惊人。
7. **经常帮助跷家人 :115-139**：maskfloat"命中计数器"技巧——Select 命中处写 1 否则 0，两张计数相加再 EQ 0 比较，**免费得到补集掩码**，三分支只造两张比较表。
8. **经常帮助跷家人 :165-168、:266-335**：cos=sin(π/2−θ) 复用同一 CORDIC；CORDIC 12 轮纯 Mul/Add/Sub 无查表依赖，向量流水对 910B 友好。
9. **HustAga :68、:102**：`DataCopyExtParams{KT 行, W·KH 字节, (H−KH)·W·esz}` 2D 条带一次搬进 UB——(T,H) 窗口整条进 UB 后 W 向滑窗**零重搬**，输入读次数 = 输出行数而非窗口元素数。
10. **HustAga :75-98**：懒坐标解码 + interval 表按 (batch,plane) 缓存——分数池化的 interval 计算本来就是每平面 O(outputSize)，缓存后整个 plane 只算一遍。
11. **HustAga :107、:349-372**：`ReduceMax(src,src,src,count,true)` 第四参 true 顺带吐 argmax（16 位类型索引藏在低 16 位 reinterpret 拆出）——**Max 与 argmax 一条指令**，免去 Compare+Select 维护索引链。
12. **NoOne :185**：`value > ans || value != value` 的 NaN 主动传播，一行对齐 PyTorch max 语义。
13. **拿了橘子跑 :134-219**：interval 序列整条向量化生成（CreateVecIndex→Adds→Muls→Cast TRUNC→Adds 负偏移），floor(u·α) 用标量一次算完广播——比逐元素 get_intervals 快一个数量级。
14. **拿了橘子跑 :267-289**：**Gather 的偏移张量逐 lane 不同**——分数池化每个输出位起点都不一样，"变偏移 Gather + Max + 同掩码 Select 维护 argmax"把整行窗口归约压成 poolSizeW 轮向量指令。
15. **摆烂队 :79-91、:162-165**：`BlockReduceMax + 字节位 mask + Gather 8 连槽打包`——把"每输出元素归约自己的小窗口"转成"8 元素组块归约"，W 方向一次指令完成，mask 按窗口宽度 switch 换档。
16. **摆烂队 :1100-1127**：注释里留下完整 shape/类选型实测对照表——提交里最值钱的文档。
17. **xt5 :76**：`(index & 31) == GetBlockIdx()` 按目标地址位分核——无原子类型（bf16）下消除跨核竞争的极简方案，代价只是读放大。
18. **xt5 :59-64、:77**："Duplicate 16 个 0 + 槽 0 放值"凑 DataCopy 最小搬运粒度的原子散射。
19. **NoOne :66-68 / xt5 :97-107**：bf16 内存用 `GlobalTensor<half>`/int16 视角清零——位布局相同绕接口缺失。
20. **HustAga grad :31-41**：core0 清零 + workspace 自管 SyncAll 屏障——清零与散射的跨核时序问题标准解。

---

## 三、不容易想到的（需要注意）

1. **分数池化的窗口是逐元素不规则的**：常规池化窗口对齐可折叠成固定 stride 滑窗；这里 floor((i+u)·α)−floor(u·α) 使每个输出位的窗口起点独立——四家不约而同落到 Gather 变偏移/逐元素散射，没人能折叠窗口。
2. **ReduceMax 第四参 true 附赠 argmax**（HustAga :107），且 16 位类型的索引藏在低 16 位需要 reinterpret 拆——文档少提的隐藏返回通道。
3. **Gather 的 offset 参数可以吃"逐 lane 不同的 uint32 偏移张量"+ 常量偏移叠加**（拿了橘子跑 :280、HustAga :106）——不规则访存的万金油。
4. **BlockReduceMax 的 mask 是按字节的位与**（摆烂队 :79-91 用 0x01/0x03/…/0xFF 表示窗口宽 1..8）——块归约指令的掩码粒度是"每 lane 一字节"，可以用来在块内"裁掉"无效槽。
5. **掩码可以 Or 合并**（Tangefly :117）、**计数器可以相加求补集**（经常帮助跷家人 :129/:139）——比较结果不止能喂 Select。
6. **cos 不用单独实现**：sin(θ+π/2)（彳亍口巴 :147-149）或 sin(π(0.5−x²/2))（经常帮助跷家人 :165-168）任一复用即可。
7. **bf16 想对齐 CPU golden，必须"每一步算术都 Cast 回 bf16 再继续"**（HustAga :229-236、NoOne :65-100、拿了橘子跑 :138-199、摆烂队 :569-581）——只回舍最终结果不够，中间路径舍入差会累积。
8. **bf16/half 的 stride 也按半精度算**（摆烂队 :575-581：Div 后 Cast RINT 回 half 再当 stride 用）——golden 侧连 α 都是被舍入过的。
9. **原子加可以用"16 元素 1 有效 15 零"凑粒度**（xt5 :59-80）；反过来**散射地址可以按 index 位型分核消除原子需求**（xt5 :76）。
10. **清零 bf16 = 清零 int16**（NoOne :66-68、xt5 :97-107、拿了橘子跑 :85-88）——三处不约而同。
11. **SyncAll 有两个版本**：带 workspace 的 `SyncAll(workGm, work)`（HustAga grad :40，workspace 按 256B/核备）与无参内建版（xt5 :116）——前者用于需要自定义共享标志区的场景。
12. **超大门限短路**（36974，Cephes 调出来的数）：1/(πx) 项在 fp32 下小于精度、C(x) 就等于 0.5——省掉一整条渐近链（经常帮助跷家人 :121-127）。
13. **输出 shape 可以直接读 GetOutputShape(0)**（拿了橘子跑 host :102-113），不必按 ratio 重算——框架在比赛环境里已把输出 shape 推好。
14. **双缓冲队列当"单槽搬运通道"用**（HustAga :103-104 EnQue 后立刻 DeQue）——只为满足 DataCopyPad 的队列纪律，不是真流水。

---

## 四、容易想错的（要避免）

### A. 这份代码自己写坏的（反面实例）

1. **xt5 grad :144-146：fp32/fp16 分支 `return;` 直接空跑**——float/half 的 grad 输出完全未初始化，正确性为 0；`return` 后 6 行完整实现成弃用尸体。本族最大翻车。
2. **摆烂队 fmax3d :494-762/:763-1081：half/bf16 类没有 indices 输出通道**——`return_indices=true` 的 half/bf16 用例静默丢输出。
3. **摆烂队 fmax3d :379：`int indices;` 未初始化**——窗口内值全为 NaN 时 `temp>max` 永不成立，索引输出未定义。
4. **经常帮助跷家人 host :43 + kernel 零 GetBlockIdx**：`SetBlockDim(coreNum)` 多核但所有核算同一份全量数据、重复写同值——不报错的假并行（与 60 号 RLSE 的 U/只有我同病）。
5. **NoOne host :47-50/:61、xt5 host :84-86：printf/std::cout 留在提交版**——host 侧每次 tiling 都打印。
6. **NoOne kernel :98-152：FastProcess 死码 + 自注释 "fast but 存在误差"**——按输出分核会破坏"每核独占通道"前提，作者留下但没敢用。
7. **xt5 bf16.h :16-24：`size = blockSize` 覆盖掉原分块逻辑**（原逻辑整段注释）——tiling 传进来的 smallSize/incSize/formerNum 全部无效，靠 GM 不越界侥幸。
8. **Tangefly :269-278：COEF_SN/SD 全套系数死码**；:117 Or 结果无人消费——移植不清理。
9. **U :256：π 截断为 3.1415926535f**——区间归约边界处会引入可测误差（别家都是 3.14159265358979…）。
10. **彳亍口巴：阈值 1.6 + 渐近链无大 x 短路**——Cephes 的 2.5625 是与多项式误差界配套的，缩小区间省不了多少（区间分支本就便宜），却让渐近域扩大、大 x 精度风险上升；x→大时 θ 巨大而 SinCompute 只归约一次。
11. **拿了橘子跑 fmax3d：NaN 不传播**（−inf 初值 :335/:342，Max 恒弃 NaN）——与 NoOne :185 传播派语义相反，同一道题两派，golden 若含 NaN 必翻一边。
12. **拿了橘子跑 grad :66-75 SetZero() 死码** + host :3/:5 BUFFER_NUM 重复 #define。
13. **HustAga fmax3d host :86-92：InferShape 把输入 shape 抄给输出**——池化输出形状明明不同；4 家 host 全这么写（U/NoOne/摆烂队/xt5 grad 同），全靠框架兜底，脱离比赛框架即错。
14. **HustAga grad :30：workGm 320 硬编码**——核数 ≠40 即越界。
15. **摆烂队 host :69 `SetBlockDim(40)`、half/bf16 双层 4×10 网格硬编码**——换卡即废。

### B. 读者容易踩的坑（读代码时别上当）

1. **InferShape 的 `*y=*x` 不可信**：真实输出 shape 由 host TilingFunc 读 attr/输出 shape 决定（拿了橘子跑 :102-113 才是真相源），别拿 InferShape 当文档读。
2. **floor((i+u)·α)−floor(u·α) 里两处 floor 必须用同一份 u·α**：任何一家在中间"优化"掉一次舍入，区间边界就会漂——看 interval 代码先核对舍入次数是否与 golden（CPU bf16/half）一致。
3. **`int32_t` 截断 ≠ floor**：正数域 CAST_TRUNC 就是 floor，但 interval 全为正才成立；改负数输入/起点要重新想。
4. **ReduceMax/Gather/Compare 的 repeat 粒度按 256B**：Tangefly :35-38、:100 专门为 CompareScalar 上取整——长度不凑 repeat 会踩未定义段。
5. **DataCopy 2D 的 srcGap 是"行间跳过的字节数"**（HustAga :68 `(H−KH)·W·esz`）——符号搞反就搬错条带。
6. **原子加只保证单次写**：清零必须先于一切散射（HustAga grad :31-41、xt5 :88-116 都为此上 SyncAll）——复用时漏屏障就是数据竞争。
7. **return_indices 是 host 属性**：TilingKey 分流（HustAga :72-75、拿了橘子跑 :82-84）或 kernel 内分支（NoOne :17-19）都可，但 half/bf16 没实现索引时 host 还收 true 就是接口谎言（摆烂队反面）。
8. **TILING_KEY 与 kernel 分支要对账**：xt5 host 设 key1/2、kernel key1 是 `return`——host 配枪 kernel 没弹（与 60 号 Tangefly 末轴空 kernel 同型）。
9. **mask 位型直接灌初值**（拿了橘子跑 :334/:338 `*(uint32_t*)&max_scale=0xff800000`）读起来像魔数，其实是 −inf 的 IEEE 位型——改类型别忘改位型（half 是 0xfc00）。
10. **同一个公式两种阈值并存**：区间分支 2.5625（Tangefly/U/经常帮助跷家人）vs 1.6（彳亍口巴）——移植 Cephes 时改阈值 = 改误差预算，不是自由参数。

---

## 五、横向对比表 + 与我方可迁移清单

### 5.1 fresnelcos 四家对比

| 维度 | Tangefly (900行) | U (412) | 彳亍口巴 (474) | 经常帮助跷家人 (523) |
|---|---|---|---|---|
| 区间阈值 | 2.5625（Cephes 原配） | 2.5625 | **1.6** | 2.5625 |
| 超大短路 36974 | 有（Select 网格） | 无 | 无 | 有（独立分支） |
| Horner 形态 | 循环 Polevl/P1evl | 循环 | **全手工展开** | 循环 |
| sin/cos 方案 | 2π 归约+5/4 项泰勒 | ±π/4 归约+象限翻转+3/2 项泰勒 | 官方 sin 多项式内联（sin(θ+π/2) 复用） | **CORDIC 12 轮**（sin(π/2−θ) 复用） |
| 符号处理 | 掩码 Select 三连 | ±1 三值乘 | **half/bf16 位 Or 注入** | ±1 乘 |
| 精度主干 | half/bf16 全程 fp32 | 同左 | 同左 | fp32 主干 |
| 多核 | SetBlockDim(1) | 1 | 1 | coreNum 但**零偏移（假并行）** |
| 独有亮点 | 掩码 Or 合并 | Reciprocal+象限查表 | 符号位注入+展开零循环 | 命中计数器+CORDIC |
| 主要反面 | 死系数+死 Or | π 截断、双 DataCopy | 阈值 1.6 赌精度 | 假并行、7 个死缓冲 |

### 5.2 fractionalmaxpool3d 四家对比

| 维度 | HustAga (717) | NoOne (397) | 拿了橘子跑 (1075) | 摆烂队 zip (1329) |
|---|---|---|---|---|
| 总体策略 | 逐输出点暴力 + 2D 条带复用 | 纯标量 GM 直读直写 | 行向量化（Gather+Max 按行扫） | H 先折 + W 打包 BlockReduceMax |
| interval 生成 | 标量 get_intervals + 表缓存 | 标量 + 钳位 | **全序列向量化** | 向量化（CreateVecIndex） |
| W 归约 | Gather+ReduceMax(带 argmax) | 标量三重循环 | Gather+Max+Select 索引链 | **Gather 8 连槽+BlockReduceMax+字节 mask** |
| argmax 方案 | **ReduceMax(true) 硬件附赠** | 标量记录 | Compare/Select 同掩码维护 | 向量 GE+Select 维护索引 |
| bf16 处理 | Cast fp32 归约 | 逐步 RINT 模拟 | fp32 域 Max | fp32 域 + stride 半精度模拟 |
| NaN 语义 | 未特判 | **主动传播** | 不传播（−inf 初值） | 未特判 |
| 多核 | big/small 均分输出点 | 64B 对齐均分 | big/small 按 NC | 40 核 / 4×10 双层硬编码 |
| 主要反面 | InferShape 抄输入 | 全标量最慢 | NaN 派分歧+800 行重复 | half/bf16 无 indices、未初始化索引 |

### 5.3 fractionalmaxpool3dgrad 四家对比

| 维度 | HustAga (243) | NoOne (329) | xt5 (647) | 拿了橘子跑 (407) |
|---|---|---|---|---|
| 清零 | core0 InitGlobalMemory+自管 SyncAll | 每核清自己通道 | core0 清全部+SyncAll | 每核 16K 块清自己段 |
| 分核 | 按输出元素（bf16 按目标区间） | 按 NC 通道 | **按 index&31 目标地址位** | 按 NC 通道 |
| 累加原语 | SetAtomicAdd+单元素 DataCopyPad | 标量 RMW | SetAtomicAdd+16 元素(1 有效) | 标量 RMW |
| bf16 精度 | 原子直加 | fp32 模拟+RINT | bf16 原子直加（另有未接线 fp32 中转版） | fp32 模拟+RINT |
| 读放大 | 1× | 1× | **32×（全量扫索引）** | 1× |
| 主要反面 | workGm 320 硬编码 | printf 残留+死码 FastProcess | **fp32/fp16 分支 return 空跑** | RMW 依赖独占前提 |

### 5.4 我方可迁移清单（每条=公开实现行号 → 我方要做什么 → 预期收益）

1. **ReduceMax(src,src,src,n,true) 附赠 argmax**（HustAga :107、:349-372）→ 我方 maxpool/max 类算子的 argmax 维护链可整体换成一条归约指令 + 低 16 位拆包 → 省一轮 Compare+Select。
2. **Gather 变偏移张量做不规则窗口**（拿了橘子跑 :267-289、HustAga :106）→ 凡是"每元素访问起点不同"的访存（分数池化/动态卷积窗口/不均匀采样）都套这个，禁止标量 GetValue 循环 → W 向归约数量级加速。
3. **BlockReduceMax + 字节 mask + Gather 打包**（摆烂队 :79-91、:162-165）→ 小窗口（≤8/≤16）批量归约的标准件；窗口宽 switch 出 mask 即可 → 摆烂队以此在基础性能赛过线。
4. **2D DataCopyPad 条带复用**（HustAga :68/:102）→ 窗口 (T,H) 维一次搬运、W 维滑窗，输入读次数从 O(窗口元素) 降到 O(输出行)。
5. **interval 序列整条向量化**（拿了橘子跑 :134-219）→ 分数池化/adaptive 池化类 host 侧公式一律向量化进 kernel，禁逐元素标量 get_intervals。
6. **bf16 精度对齐三件套**：逐算术步 Cast RINT 回 bf16（NoOne :65-100）+ stride 半精度模拟（摆烂队 :575-581）+ 最终 RINT 回写 → 我方 bf16 golden 对不齐时先查"中间舍入次数"。
7. **无原子类型的多核散射**：按目标地址位分核（xt5 :76）或按目标区间分核（HustAga grad :66-87）→ 我方 scatter/grad 类在 bf16 上不再赌原子支持。
8. **"16 元素 1 有效 15 零"原子散射**（xt5 :59-80）→ DataCopy 最小粒度限制下做单点原子加的通用垫片。
9. **sin/cos 复用与归约省项**：象限翻转后泰勒降阶（U :211-251）、cos=sin(±π/2±θ)（彳亍口巴 :147-149 / 经常帮助跷家人 :165-168）、CORDIC 向量化（经常帮助跷家人 :266-335）→ 我方超越函数算子按"先归约半径、再定级数"的顺序设计。
10. **符号位 Or 注入**（彳亍口巴 :88-98）→ 半精度奇函数类算子的符号处理零开销方案。
11. **interval 表按 (batch,plane) 缓存 + 懒坐标解码**（HustAga :75-98）→ 多输出维度的坐标重算只在"换 plane/条带耗尽"时发生。
12. **反面防线**：写完 kernel 先 grep `GetBlockIdx` 对账 SetBlockDim（经常帮助跷家人假并行）；grep `TILING_KEY_IS` 对账 host SetTilingKey（xt5 return 空分支）；grep `printf\|cout` 清提交版（NoOne/xt5）；bf16+可选输出通道先确认有实现再收 true（摆烂队丢 indices）。
