# v2219 · Cube(AIC) + Vector(AIV) 混合编程：L2 乒乓 Ring 设计

> **本轮任务书的前提**（用户）：上一版 `capacity.txt` 踩了一个错前提 —— 它假设把整格距离掩码一次性存进 `out`。
> 正确形态是 **L2 驻留双缓冲 Ring**：AIC 按块循环产出掩码，AIV 读走 → 比较 → 压实 → 写回，
> 环本身只有几十~几百 KB，住在 `out` 的尾段，`workspace` 恒 0。
>
> **本文档的结论**：前提修正**成立**，容量 objection **作废**（它从来不是瓶颈）；
> 但修正之后**判决不变**：这一族仍然**过不了 +0.50 均分的门**，只是死因换了一个 ——
> 不是"存不下"，是"**省下来的算术只占 `t` 的 15%~28%**"，而环无论如何都拿不走剩下的 72%~85%。
> 唯一留下活口的是 **c3**，它的上限在 `+0.30 ~ +1.4` 之间，取决于两个**未测**的数（`bq`、回读带宽）。
>
> 状态标记：`[V]` = 本仓真机/判题机读数；`[M]` = 模型；`[UNVERIFIED]` = 无 NPU 时的预测，必须带反证条件。

---

## 0. 判决书（先看这张表）

| 格 | 稠密点对（AIC 必须算） | AIV 今天实际触碰 | **稠密/触碰** | 环省下的算术 | 环之后最好 `t` | Δ均分 |
|---|---|---|---|---|---|---|
| **c3** | 2.05e7 | 5.38e6 ~ 2.05e7 | **1.0~3.8×** | 9.3 ~ 35.6 µs | 33.0 ~ 59.2 µs | **+0.30 ~ +7.22** |
| **c4** | 5.15e8 | 4.38e7 | **11.8×** | 114 µs | **592.7 µs（比现在 413 还慢 44%）** | **−0.38** |
| **c6** | 1.77e8 | 4.33e6 | **41×** | 11.3 µs | **283.5 µs（比现在 187.7 还慢 51%）** | **−0.37** |
| c1/c2/c5/c7/c8 | — | — | — | 算术占比 ≤ 20% | — | ≤ 0 |

三条硬结论：

1. **容量 objection 死了**：环只要 **16 KB/核（20 核 = 320 KB）**，占 c4 的 `out` **1.2%**、c3 的 **25%**、c6 的 **9.5%**。
   任务书里的"64 KB/核 × 20 = 1.28 MB"是**上限**，实际不需要那么大（见 §3.2）。
2. **真正的死因是分母，而且收两道税**：`Mmad` **只做乘加，不做剪枝、不做索引、不做比较** ⇒ AIC 只能算**稠密积**，
   而 AIV 今天算的是**过闸（剪枝）后**的点对。于是：
   ① **过道**涨到稠密点对 × 1 B（c4 **515 MB**、c6 **177 MB**）；
   ② **AIV 自己的比较量**也涨（c4 **19 → 223 µs**、c6 **1.9 → 77 µs**）—— 这一条以前没人算过，它才是致命的那一半。
   c4 稠密/触碰 = **11.8×**、c6 = **41×** ⇒ **c4/c6 不是"收益小"，是比现在还慢**，与环做得多好完全无关。
3. **c3 是唯一活口，但它自己的两个数没测**：`bq`（每查询过闸的块数，预登记值 **2.07**）与
   AIV 回读带宽（实测锚 223 B/cycle vs 管道价 3020 B/cycle，差 13 倍）。
   按预登记 `bq=2.07` 算是 **+0.30**（**低于门**）；只有 `bq ≥ 4.28` 才到 **+0.74**；`bq = 9.00`（满扫）才 **+7.22**。

**⇒ 回答任务书的最后一问：现在**不要**建 `v2219-cube-probe`。** 理由与"什么情况下要建"见 §6。

---

## 1. 真实硬件调用片段（逐字，来自 `refs/`，同平台真实提交过的算子）

### 1.1 AIC 常驻服务核 + 跨核乒乓握手（`refs/others/code/op_kernel/pinv_cube_residual.h`）

这是本仓能找到的**唯一"真 AIC 服务核"先例**：AIC 进 `for(;;)` 等命令字，AIV 用标量 `SetValue` 下命令，
两侧用 `CrossCoreSetFlag/CrossCoreWaitFlag` 的 `PIPE_FIX` / `PIPE_MTE3` 通道对齐。

```cpp
// pinv_cube_residual.h:14-21  (AIC 侧：等命令 -> 读命令 -> 退出)
__aicore__ inline void PinvCubeService(GM_ADDR ws,GM_ADDR inverse,const LinalgPinvCubeTilingData &data){
    auto base=PinvCubeArea(ws,data.base);uint32_t n=data.base.cols;
    GlobalTensor<int32_t> control;control.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t*>(base));
    for(;;){
        CrossCoreWaitFlag<2>(8);
        DataCacheCleanAndInvalid<int32_t,CacheLine::SINGLE_CACHE_LINE,DcciDst::CACHELINE_OUT>(control);
        int32_t command=control.GetValue(0);
        if(command==0){PipeBarrier<PIPE_ALL>();CrossCoreSetFlag<2,PIPE_FIX>(10);return;}
```

```cpp
// pinv_cube_residual.h:50-59  (AIC 侧：一次 matmul + 回旗；注意 mm.SetHF32(false))
            matmul::Matmul<A,B,C,C,CFG_MDL> mm;mm.Init(&data.correction,&pipe);mm.SetHF32(false);
            uint32_t tile=((n+GetBlockNum()-1)/GetBlockNum()+15)/16*16,row=GetBlockIdx()*tile;
            if(row<n){
                mm.SetOrgShape(n,n,n);mm.SetSingleShape(n-row<tile?n-row:tile,n,n);
                mm.SetTensorA(a[row*n]);mm.SetTensorB(b);mm.IterateAll(c[row*n]);mm.End();
            }
            PipeBarrier<PIPE_ALL>();pipe.Destroy();
        }
        PipeBarrier<PIPE_ALL>();CrossCoreSetFlag<2,PIPE_FIX>(10);
```

```cpp
// pinv_cube_residual.h:65-73  (AIV 侧：写命令 -> DCCI -> 四件套对齐 -> 取结果)
    if(core==0){
        control.SetValue(0,2);control.SetValue(1,static_cast<int32_t>(batch));
        DataCacheCleanAndInvalid<int32_t,CacheLine::SINGLE_CACHE_LINE,DcciDst::CACHELINE_OUT>(control);
    }
    SyncAll();PipeBarrier<PIPE_ALL>();CrossCoreSetFlag<2,PIPE_MTE3>(8);CrossCoreWaitFlag<2>(10);SyncAll();
    SetFlag<HardEvent::V_MTE2>(0);WaitFlag<HardEvent::V_MTE2>(0);
    DataCopyPad(out,product[core*n],DataCopyExtParams{static_cast<uint16_t>(owned),n*4,(cores-1)*n*4,0,0},DataCopyPadExtParams<float>{false,0,0,0});
```

**三个可直接抄的工程事实**：
* `CrossCoreSetFlag<2, PIPE_FIX>(10)` 是 **AIC→AIV** 方向的旗（`flagId=10`），`<2>(8)` 是 **AIV→AIC** 方向（`flagId=8`）。
  `<2>` 是"2 个核一组"的 MIX 语义，正好对应 `MIX_AIC_1_2` 的 1:2 配比。
* **AIC 侧每轮都做一次 DCCI 再 `GetValue`** ⇒ 本仓口径：**跨核标量信箱必须 `DataCacheCleanAndInvalid`**（写侧写完也要 DCCI）。
  `pinv_cube_residual.h:19 / :67 / :78 / :169` 共 4 处，**没有一处例外**。
* 退出协议：AIV 写 `command=0` → `SyncAll();PipeBarrier<PIPE_ALL>();CrossCoreSetFlag<2,PIPE_MTE3>(8);`，
  AIC 收到后 `return` 并 `CrossCoreSetFlag<2,PIPE_FIX>(10)` 回旗。**AIC 永远不会无条件等待，AIV 也不用无条件等 AIC**
  （AGENTS §4 的"必 TLE"红线就是这条）。

### 1.2 `Mmad` + `Fixpipe` 的裸 API 三件套（`refs/others/code/op_kernel/pinv_dsl_window.h`）

比 `matmul::Matmul` 高层接口更适合我们的，是同一份代码里的**裸 `Mmad`/`Fixpipe` 封装**（它自己也是这么写的）：

```cpp
// pinv_dsl_window.h:43-47  (Mmad + 强制关 HF32)
template<class T,class U,unsigned M,unsigned N>
__aicore__ inline void mma(LocalTensor<T>a,LocalTensor<T>b,LocalTensor<U>c,bool init,unsigned k,unsigned char=0){
 if constexpr(sizeof(T)==4)SetHF32Mode(HF32Mode::DISABLE);
 MmadParams p;p.m=M;p.n=N;p.k=k;p.cmatrixInitVal=init;Mmad(c,a,b,p);
}
```

```cpp
// pinv_dsl_window.h:64-67  (L0C -> GM，ROW_MAJOR)
template<class T,class U,class Layout,unsigned M,unsigned N,bool Relu=false>
__aicore__ inline void copy_l0c_to_gm(GlobalTensor<U>d,LocalTensor<T>s,unsigned stride,unsigned rows=0,unsigned cols=0){
 FixpipeParamsV220 p;p.nSize=cols?cols:N;p.mSize=rows?rows:M;p.srcStride=M;p.dstStride=stride;p.ndNum=1;p.srcNdStride=0;p.dstNdStride=0;Fixpipe<T,U,CFG_ROW_MAJOR>(d,s,p);
}
```

```cpp
// pinv_dsl_window.h:20  (GM -> L1 的 Nd2Nz：Mmad 的输入必须是 NZ 排布)
__aicore__ inline void br_load_a_shape(...){Nd2NzParams p;p.ndNum=1;p.nValue=rows;p.dValue=cols;...;DataCopy(d,s,p);}
```

**两条关键读法**：
1. `SetHF32Mode(HF32Mode::DISABLE)` 是 `if constexpr(sizeof(T)==4)` 才写的 —— 也就是说**fp32 路径必须显式关 HF32**，
   而上届文档里的 `SetMadType(MatrixMadType::NORMAL)` **在 CANN 9.2.1 的 kernel 侧不存在**（只有 host tiling 类有这个类型）。
   ⇒ 我们的 skeleton 里**只写 `SetHF32Mode(HF32Mode::DISABLE)`**，不写 `SetMadType`。
2. `FixpipeParamsV220` **没有 α·C+β·B 通道**（字段只有 `nSize/mSize/srcStride/dstStride/ndNum/srcNdStride/dstNdStride/quantPre/deqScalar/reluEn`）
   ⇒ 落 GM 只能是 `C` 本身（或量化后的 C），**不能"顺手加个偏置"**；`-r²` 必须折进 `B` 矩阵的常数项（见 §2.1）。

### 1.3 每 tiling key 指定 kernel 类型（`refs/others/code/op_kernel/tiling_key_linalg_pinv.h:22-25`）

```cpp
ASCENDC_TPL_ARGS_SEL(... ASCENDC_TPL_BOOL_SEL(CUBE, 1), ASCENDC_TPL_BOOL_SEL(RECT, 0), ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIC_1_2),),
```

⇒ **`MIX_AIC_1_2` 只挂在 `CUBE=1` 的那几个 key 上**，同一个算子的其它 key 是 `AIV_ONLY`。
这正是我们需要的形态：**把 MIX 只给 ms 四格用的 key**，µs 四格继续 `AIV_ONLY` ⇒ 白拿不到 MIX 税（详见 §2.3）。

---

## 2. 任务书第二问：真 MIX（`workspace[0]=0`）能不能编过、能不能跑？

### 2.1 先说结论（分三层，不要混）

| 问题 | 回答 | 依据 |
|---|---|---|
| `workspace[0]=0` + 真 `MIX_AIC_1_2` 是否**违反**文档？ | **是"措辞上"违反，但没有规定后果** | AGENTS §4(c) 逐字：纯 cube/纯 vec 算子强制设 MIX 时 workspace 不能为 0，"**但全页没有写违反的后果**"（同区块第 3 条才写"会编译报错"，这条不写） |
| 我们能否**保住** `workspace=0`？ | **能，而且必须** | 环全部住在 `out` 尾段，AIC↔AIV 信箱 4 B 也在 `out` 尾段 ⇒ 零 GM scratch。AGENTS §3② 红线 = `workspace_bytes` 严格 0 |
| 本仓有没有"真 MIX + 非空 AIC"的通过记录？ | **没有** | `v442-mixonly` 是**宏通道**（`KERNEL_TASK_TYPE_DEFAULT`），AGENTS §4(a) 已证该宏在 Tiling 模板编程下**不生效** ⇒ 它 8/8 Pass 只证明"什么都没变"，**不是** MIX 的证据 |

⇒ **`workspace=0` + 真 MIX 能否编过/跑通，本仓零证据**。这是 probe 要回答的**唯一**问题，
而 §0 已经说明：**为它花一发不值得**（除非 §6 的两个数先被量出来）。

### 2.2 复用 `out` 尾段做 AIC→AIV 的 L2 乒乓环：合法，且零冲突（给定排程）

**合法性**：`out` 是 `int64 [2, m, k]`，题面只规定"每条查询写 k 个槽、未命中写 `(-1,-1)`"，
**不规定"除答案槽外不许写"**（题面没有"只许写答案槽"的约束；`out` 是出参缓冲区，不是只读映射）。
实际风险只有一条：**环占用的字节恰好是某些查询的答案槽**。

**零冲突的排法**（这是本节的核心，任务书里"最后 10% 查询"的说法需要修正）：

* 环起点对齐到 **512 B**（L2 cache line），放在 `out` 的**尾段**：`ring = [out_end - RING, out_end)`。
* 环占用 `RING / (16k)` 条查询的答案槽 ⇒ **这些查询必须最后处理**，且它们的答案要在**环释放之后**才写。
* 于是需要**双段错位**：第一段用尾段环；第一段结束后环整体搬到**首段（已写满、可覆盖）**，第二段用首段环。
  两段的交界 = `RING` 字节处，只搬一次，成本 = 320 KB 的 GM→GM（或干脆重建，环是 scratch，内容无意义）。

**逐格占比**（`ring_cost.py` [1]，环 = 2×(128q,128p) int8 = 320 KB）：

| 格 | `out` | 环占 `out` | 是否要双段 |
|---|---|---|---|
| c4 | 26.4 MB | **1.2%** | 否（尾段 1.2% 的查询最后做即可，或直接双段） |
| c3 | 1.28 MB | **25%** | **是**（必须双段错位） |
| c6 | 3.46 MB | 9.5% | 建议双段 |
| c1/c5/c7 | 9.6 KB / 5.2 MB / 9.6 KB | 3.3% / 6.3% / 3.3% | c1/c7 的 `out` 只有 9.6 KB ⇒ **环比整个 out 大 33 倍，放不下** ⇒ 这两格**结构上不可能用环**（它们本来也不需要） |

⇒ 任务书"完全驻留 L2 且轻松放进 c4 26 MB / c5 5.2 MB / c6 3.4 MB 的尾段"**基本正确**，
但两处要改：① **c1/c7 的 out 装不下**（9600 B ≪ 320 KB）；② **c3 占 25%**，不是"尾段一点点"。

### 2.3 一个白拿不到的陷阱：MIX 税只能靠**逐格 kernel type** 规避（已经不是问题）

`v442-mixonly`（AIC 空臂）vs `v431-pairnb` `[判]`：**ms 四格 ±0.3%（噪声内）**，
**µs 四格 c1/c2/c7/c8 = +34% / +37%**（≈ −5.35 ~ −7.36 均分）。
但那个包走的是**死门**（宏），所以这组读数**不能**当"MIX 的代价"用；它能当的只有一件事：
**"起了 Cube 核、AIC 空转"这件事在 µs 四格上会慢 34~37%**。
只要按 §1.3 的形态把 `MIX_AIC_1_2` 挂到**只有 ms 格会命中的 tiling key** 上，
µs 四格继续 `AIV_ONLY` ⇒ 这 34% 与我们的设计**不相交**。
**⚠️ 未解矛盾（必须记一笔）**：`v442` 带着 `ws[0]=45056` 却**没有** 1.1 ms 的 workspace 惩罚（c4 只 +0.17%），
与 AGENTS §3② 的"任何非零 workspace 固定 ≈1.1 ms"直接冲突。最可能的解释是惩罚来自
`GetLibApiWorkSpaceSize()` 那段**每次 launch 都被清空的保留区**（`v1691-wsprobe2` 正是把它算进去的），
而不是用户自己的字节数。**这条矛盾不许拿来当任何设计的依据。**

### 2.4 精度：折项形式能用，但**必须**关 HF32，且**必须**留保护带

折项：`d²(x,q) = [-2x, -2y, Sx, 1] · [qx, qy, 1, -r²]ᵀ`，`K=4`（fp32 补到 8，fp16 补到 16）。
`-r²` 折进 `B` 的第 4 个常数项（**每查询一个值**，`B` 是按查询块装的，所以免费）；
`Sx = x²+y²`、`Sq` 那份换成 `-r²` 后，`A` 侧常数项恒为 1（`A` 按点块装，可复用）。

`test_precision.py` 的实测（`gold` = 先减后乘 fp32，即现行 `RadiusDist2` 口径）：

| 口径 | 随机点翻判率 | 候选几何（2r 窗内）翻判率 | 保护带外翻判 | 最坏 γ |
|---|---|---|---|---|
| **fp32 + `SetHF32Mode(DISABLE)`** | **0 / 1.8e7 = 0** | 5.2e-4（受 C/r 支配） | **0** | **20.9 u** |
| hf32（HF32 漏关） | 1.18e-5（×660） | 8.8e-3 | 0 | 13.1 u |
| **fp16nat**（输入本来 half，金标也是 half） | **0 / 2e7 = 0** | 4.2e-4 | **0** | 13.1 u |
| fp16in（把 fp32 数据塞进 half） | 2.0e-2 | 3.3e-1 | **633 419** | **59 411 u** |

**四条结论**：
1. **fp32 折项 + HF32 关 = 可用**：翻判只出现在 `|d²−r²| ≤ γ·u·max(Sx,Sq)` 的薄带里（γ ≤ 20.9，u = 2⁻²⁴），
   带外翻判 **0 例**（1.2e8 样本）⇒ 只要对带内点回退精确重算，语义**完全**等价。
2. **HF32 必须关**：翻判率 ×660、保护带 ×4e3（`p_band` 从 1.3e-6 涨到 1.0）⇒ 回退量级变成"全部"。
   这条与 AGENTS §4 第 5 条一致，但**修法换了**：不是 `SetMadType`，是 `SetHF32Mode(HF32Mode::DISABLE)`。
3. **fp16 格（c3/c5/c7/c8）可用 half `Mmad`**，前提是**输入张量本来就是 half**（`fp16nat` 行：0/2e7）。
   若把 fp32 数据 cast 成 half 喂进去（`fp16in` 行），误差 γ = 5.9e4 u、带外翻判 6.3e5 个 ⇒ **c4/c6 绝不可用 half**。
4. **保护带宽度随 (C/r)² 膨胀**：`band ≈ 12u·(C/r)²`。C 是坐标量级、r 是半径。判题 `r ∈ {0.1, 0.126, 2.0}`，
   若 C≈32 而 r=0.126 ⇒ `C/r = 254` ⇒ 带回退率 **4.6%**（`ring_cost.py` 用 5%），可承受；
   若某 fixture 的 `C/r > 3000`，带回退率会逼近 100%，这条**前提必须先测**。

---

## 3. Ring 的规格、布局与成本（`ring_cost.py`）

### 3.1 环为什么必须是 128×128，不能是 64×64

`Fixpipe` 的固定开销 **11.4 tick/次，与块大小几乎无关** `[V]`（`build/devlab/FIXPIPE.md`）：

| 块 | 字节 | B/tick/核 | 相对 16 KB |
|---|---|---|---|
| 64×64 int8 | 4 KB | **359** | 4.0× |
| 128×128 int8 | 16 KB | **1437** | 1.0× |

⇒ 用 64×64 等于把 AIC 的导出效率砍到 1/4、把握手次数 ×4。`ring_cost.py` [5] 实测模型：c4 用 64×64 是 **450.8 µs**，
用 128×128 是 **428.5 µs**（差 22 µs 全在握手与固定开销上）。**⇒ 一律 128×128**（`tick` 未标定 ⇒ 这 22 µs 的量级可信、绝对值不可信）。

### 3.2 环的最终规格

```
constexpr int TQ = 128;              // 每个环块覆盖多少条查询
constexpr int TP = 128;              // 每个环块覆盖多少个点
constexpr int TILE_B = TQ * TP;      // 16384 B/块（int8 掩码，1 B/点对）
constexpr int RING_B = 2 * TILE_B;   // 32 KB/核（双缓冲）
// 20 AIC × 32 KB = 640 KB
```

* `Mmad(128,128,16)` fp32 = 4 × `Mmad(64,64,16)` = **20.6 tick** `[V]`；我们的 `K=8` ⇒ **10.3 tick**。
* `Fixpipe` 16 KB = **11.4 tick** ⇒ M 管与 FIX 管**已经 1:1 平衡**，不需要三缓冲，两缓冲刚好把 FIX 的固定开销盖住。
* 每核块数：c4 134、c3 63、c6 13 ⇒ 握手 7.4 / 3.5 / 0.7 µs（按 100 cycle/次 `[UNVERIFIED]`）。

### 3.3 逐格分解（`ring_cost.py` [2]/[3]，环 2×128×128）

| 格 | 块/核 | AIC Mmad+Fixpipe | AIV 回读 | 握手 | 稠密比较 | 剩余 AIV 工作 | 环之后 `t` | Δ均分 |
|---|---|---|---|---|---|---|---|---|
| c3 | 63 | 9.3 ~ 20.3 µs | 3.8（管道）/ 51.1（实测锚） | 3.5 | — | 27.5 ~ 53.7 | **33.0 ~ 59.2** | **+0.30 ~ +7.22** |
| c4 | 1572 | 233.5 ~ 509.4 µs* | 94.8 ~ 1284 µs* | 87 | **19.0 → 223.6** | 503.4 | **592.7** | **−0.38** |
| c6 | 541 | 80.3 ~ 175.2 µs* | 32.6 ~ 441.8 µs* | 30 | **1.9 → 76.9** | 251.4 | **283.5** | **−0.37** |

`*` = **稠密积**（`m·n`），也就是 AIC 被迫算的量；这就是 c4/c6 的死因。
注意 592.7 / 283.5 **比今天还慢**（413 / 187.7）—— 不是"收益没达标"，是**净负**。

### 3.4 收益上限：算术只占 15%~28%

| 格 | 每点对总价 | 每点对算术价 | **算术占比** | 环最多能省 |
|---|---|---|---|---|
| c3（fp16，64 lane，8 op） | 0.221 cycle | 0.125 | **56%（`bq=9`）~15%（`bq=2.1`）** | 9.3 ~ 35.6 µs |
| c4（fp32，32 lane，6 op） | 0.679 cycle | 0.1875 | **28%** | 114 µs（但过道 233~509） |
| c6（fp32，32 lane，6 op） | 3.12 cycle | 0.1875 | **6%** | 11.3 µs |

⇒ **`t − 算术` 就是环之后的下界**（假设导出、回读、握手全免费）。c4 的下界是 **306.5 µs**（−26%），
c6 是 **177.2 µs**（−5.6%），c3 是 **27.5~53.7 µs**（−15% ~ −56%）。
**c4 的 −26% 即使全部兑现也只有 +0.42 均分**（与 `v2206 §3.3b` 的 314 µs / +0.42 一致），**门是 +0.50**。

---

## 4. `cube_proto.cpp` 骨架（未编译、未上机）

见同目录 [`cube_proto.cpp`](build/v2219_cube_mmad/cube_proto.cpp)。它不是可提交代码，是**接口形状的自检**：

* **不用** `KERNEL_TASK_TYPE_DEFAULT`（死门）；类型由 `tiling_key_radius.h` 里
  `ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIC_1_2)` 决定，且只给 ms 格的 key。
* AIC 侧 = `for(;;)` 服务核（抄 `pinv_cube_residual.h` 的命令字协议 + DCCI），每轮：
  `GM→L1 (Nd2Nz)` → `L1→L0A/L0B` → `Mmad(128,128,8)` → `Fixpipe<int8>` 到环槽 → `CrossCoreSetFlag<2,PIPE_FIX>(10)`。
* AIV 侧 = 宿主循环：写命令 → `CrossCoreSetFlag<2,PIPE_MTE3>(8)` → 等 `(10)` → 把环槽 `DataCopy` 进 UB →
  `CompareScalar` 得掩码 → `GatherMask` 压实 → 命中写 `out` → 下一个环槽。
* **两条不能省的纪律**：`PipeBarrier<PIPE_V>` 插在相邻 UB 读写之间；`SyncAll` 只在最外层。
* 所有 `out` 尾段的偏移都过 `Align512()`，环与答案槽之间**绝不共用一个 cache line**。

---

## 5. 把反驳堵死：三种"更乐观"的读法都不改判决

**反驳 A："过道与算术是不同资源，重叠后 `t = max(残差, 过道)`"** —— 接受，但这只是**上界**：

* c4：`max(503.4 残差, 233~509 过道) + 87 握手 = 592.7` ⇒ **+44%（净负）**。
  即使**完全免掉**稠密比较那道税（`§0` 的 19→223 µs，残差回到 299），c4 也只有 **+0.42 均分**
  （`v2206 §3.3b` 的 314 µs 口径），**门是 +0.50**。
* c6：`max(251.4, 80.3) + 30 = 283.5` ⇒ **+51%（净负）**；免掉稠密比较才回到 `max(176.4,80.3)+30 = 206` = **+0.01 均分**。
* c3：只有它可能过门，见 §0。

**反驳 B："AIC 可以只算过闸的块，不必算稠密"** —— 对，而且**这条能把 c4 的 11.8× 降到 1.0×**：
块级 gate（哪些 `(查询块, 点块)` 过闸）只有 **11 250 个 bit = 1.4 KB**，AIV 用一轮 prologue 算好，
写进环首信箱交给 AIC 即可，AIC 只对过闸的块发 `Mmad`。代价 = 一次额外同步 + 1.4 KB。
**但即使这样，c4 的算术占比仍是 28%**（`§3.4`）⇒ 上限仍是 **−26% = +0.42**，过不了门。
**⇒ 这条反对意见是真的、而且我们采纳；它改变的是"死法"，不是"死活"。**

**反驳 C："那就只在 c3 发一炮"** —— 这是 §6 的结论，也正是本文档推荐的动作（但先做 0 发成本的量测）。

再加三条**环也解决不了**的结构性风险（任何一条兑现就回到 413 µs 或更差）：

1. **AIC 服务核的启动税**：ms 四格 `blockDim=40` ⇒ 20 个 AIC 起核；`t0(B)` 只有三个判题机点
   （`t0(1)=3.547`、`t0(20)=5.090`、每块 ≈0.363 µs），**20 个 AIC 的头开销没有任何读数** `[UNVERIFIED]`。
2. **AIV 回读带宽是唯一没测过的环节**：实测锚 223 B/cycle（1.4 ms 级墙）、管道价 3020 B/cycle（8 µs 级），
   **差 13 倍**，而 c3 的判决正好卡在这个数上。
3. **`L0C→UB` 在 `dav_c220` 上是 `ReportNotSupport`**（`v2206 §2.3`）⇒ 每个 AIC 结果都必须落 GM 再读回，
   **1 B/点对是物理地板**（Fixpipe 最小落盘宽度 int8）。这条没有反转迹象。

---

## 6. 要不要立刻建 `v2219-cube-probe`？——**不要，除非先量出两个数**

**现在不建的理由**：probe 只能回答"`MIX_AIC_1_2` + `ws=0` + `Mmad` + `Fixpipe` 能不能编过跑通"，
而这套设计的收益**不取决于**能否跑通，取决于 `bq` 与回读带宽。按预登记 `bq=2.07`，
跑通之后 c3 也只值 **+0.30 均分** ⇒ 一发 probe 换一个"确认拿不到 +0.5"的结论，**负期望**。

**先做的两件 0 发成本的事**（都不需要判题额度、不需要 NPU）：

1. **量 c3 的 `bq`（每查询过闸块数）**：`build/cb01/c3scan/c3cnt.py` 已经有计数器，判题 fixture 是
   `n=16385, m=1250, k=64, fp16, bn=40`。预登记 `P(c3)=2585 ⇒ bq=2.07`（`c3scan/NOTES.md §8`）。
   把 `r` 扫到能复现判题 `t=63.061 µs` 的那档，读出 `bq`。**判据：`bq ≥ 4.28` 才继续。**
2. **量 AIV 回读带宽**：`build/devlab/fixpipe/fixpipe_k.cpp` 已有 16 KB 块的 `DataCopy` 读回计时代码，
   在千域云上把消费端改成 2~4 级双缓冲再测一次。**判据：≥ 1.2 TB/s（≈ 667 B/cycle）才继续。**

**两个判据都过 ⇒ probe 值得一发，最小步骤如下（4 步，1 发）**：

```
① tiling_key_radius.h：加一个 BOOL 轴 CUBE，只让 ms 四格的 key 带
   ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_MIX_AIC_1_2)（其余 AIV_ONLY）
   —— 本地门禁对这里零校验能力（AGENTS §4(d)），只能靠真机验收。
② host：blockDim 不变（40 个 AIV），workspace 保持 0；环偏移 = Align512(out_size) - 655360.
③ kernel：AIC 臂 = for(;;) 收命令 -> Mmad(128,128,8) -> Fixpipe<int8, QF322B8_PRE> 到环槽 -> SetFlag(10)；
   AIV 臂 = 写命令 -> SetFlag(8) -> Wait(10) -> DataCopy 环槽 -> CompareScalar -> 提前 return 到原路径。
   第一步**只验通路，不验收益**：把 AIV 的比较结果**丢弃**，时间读数只用来量握手税。
④ 反证条件（预登记）：若 c3 的 t > 70 µs（比现在 63.061 还慢），则 MIX 服务核的启动+握手税已吃掉全部算术收益 ⇒ 整族关闭。
```

---

## 7. 什么能反转这篇文档

| 反转条件 | 为什么现在不成立 |
|---|---|
| `Fixpipe` 能落 **< 1 B/点对**（1 bit 打包） | 落盘宽度只有 int8/f16/f32 三种；打包只能 AIV 做 ⇒ 净增 1.125 B/点对（`v2206 §2.4`） |
| `L0C→UB` 直通可用 | `dav_c220` 上 `ReportNotSupport`（`v2206 §2.3`） |
| AIC 能**剪枝**（只算过闸的块） | 块级 gate 其实**可以**由 AIV 先算好（11 250 个 bit = 1.4 KB）交给 AIC —— 这条能把 c4 的 11.8× 降到 1.0×，但**算术占比仍是 28%** ⇒ c4 仍只有 −26% |
| **算术占比 ≥ 50%**（R4） | 只有 c3 可能（`bq→9` 时 56%）；c4 = 28%、c6 = 6% 是钉死的 |
| 出现一个 `m·n ≈ 触碰点对` 且算术占比 ≥ 50% 的格 | 这正是 c3 的定义。**c3 的量测就是本文档留给下一轮的唯一动作** |

---

## 8. 本轮产物

| 文件 | 内容 |
|---|---|
| `capacity.txt` | 上一轮（错前提：整格掩码进 `out`）的分析，**保留不动** |
| `test_precision.py` | 折项形式的翻判率 / 保护带 / γ，四种口径 × 三种几何（`[V]` 本地数值实验） |
| `ring_cost.py` | 环规格 + 逐格分解 + 稠密/触碰比 + Δ均分（全部系数带出处） |
| `DESIGN.md` | 本文档 |
| `cube_proto.cpp` | AIC 服务核 + AIV 消费的骨架（未编译、未上机） |
