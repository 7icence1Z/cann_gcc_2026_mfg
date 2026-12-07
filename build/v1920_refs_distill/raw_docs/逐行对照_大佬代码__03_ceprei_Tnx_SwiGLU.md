# 03 · ceprei_Tnx · SwiGLU（62 个 tiling key）逐行解读

> 读的文件：`op_kernel/tiling_key_swi_glu.h`(**95 行全文，是 126 个版本的实测变更日志**)、
> `op_host/swi_glu.cpp`(1631 行，读了路由主干 427–667 + 全部 `SetTilingKey` 判定点)、
> `op_kernel/swi_glu.cpp`(7641 行，读了骨架、入口 switch 抽样、`RunTinyScalar`/`RunFixedGemv`/
> `RunFixedGemvLong` 全文 ; 19 个 Kernel 类未逐行)
> 我方对照：`我的工程/swiglu_电力/.../op_kernel/swi_glu.cpp`

---

## 0. 一句话结论

**他把 tiling key 当成"形状的编码"来用，而不是"路径的编号"。**
key = `4000+k` / `5000+k` / `50000+k*16+m` / `70000+k*4+m` —— 从 key 数字里直接反解出 shape，
kernel 里连 tiling 结构体都不用读。这是他 62 个 key 还能维护得住的原因。

---

## 1. 最值钱的东西：那份 126 版的变更日志

`tiling_key_swi_glu.h` 整个文件就是注释，记录每条路径**为什么长这样、实测多少**。
摘几条可直接复用的：

```
v127: 每个核至少两个 task round。一核一 task 时 AIC 与配对 AIV 严格串行 (实测拆开后 -8~12%)
v128: L1 slab 宽度 256(512B Nd2Nz 行) 用于 k>=512, k<512 回落到 128 (实测 -10% 1024^3, -8% 512x768)
v129: L1 常驻 bulk 路径, m,n<=128 且 k<=256 时整块 A/W 留在 L1, W 每 task 只取一次 (-9% 4096x256)
v130: bulk 面板双缓冲(2x3x64KB), 下一 task 面板与当前 task 消费重叠 → 超越官方库:
      16384x256 56.6 vs 61.1 | 8192x256 36.5 vs 42.1 | 32768x128 48.4 vs 52.2
v131: 半 K 单元把 L1 常驻扩到 k<=512 (4096x512: 46 vs 67, 8192x512: 75 vs 105)
v132: 精化 slab 引擎在 k=1024 宽 K 类也赢 (4096x1024: 170 vs 250, 2048x1024: 88 vs 96)
v134: 修两处 —— bigM_k 留 k=1024 的洞(否则 4096x1024 到不了 key4);
      半 K bulk 限 k<=256 或 (k<=512 且 m>=4096), 因为中 M 的 k=512 在 slab 上快 12~23%

★ 每个 pipe pair 独占一段 EVENT_ID 区间 (MTE2_MTE1 用 0/1, MTE1_MTE2 用 2/3,
  MTE1_M 用 4/5, M_MTE1 用 6/7) —— 这个流水深度下跨 pair 共用 ID 会配错硬件事件,
  触发 aicore MPU fault。

v124: 不再整结构体拷 tiling; 只从 tiling buffer 直读 8 个标量
      (整拷会把 TCubeTiling 一起搬进 UB, 这些小尺寸下标量管道被它拖死)
v126: 批量 bias(<=16 列) 用一次极小 DMA + 向量 cast 代替逐元素标量 UB 拷贝; 该路径跳过 V->S 握手
v121: weight/bias 标量直读 GM, 不做 DMA 往返
v113d: 运行期 chunk(<=256) 由 vecChunkElements 驱动, 小总量摊到很多 AIV 上
```

**这份日志本身就是方法论**：每个版本只改一件事，改完记下实测百分比和对比基线。
我方 2349/swiglu 的迭代记录散在 memory 里，**没有这种"一版一行 + 实测数"的表**。

---

## 2. key = 形状编码（最强的一招）

`op_host/swi_glu.cpp:620-629`：

```cpp
if (m == 1U && k >= 2U && k <= 4U)                 vectorKey = 4000U + k;
if (m == 1U && (k == 32U || k == 64U))             vectorKey = 5000U + k;
if (m >= 2U && totalOutputs <= 256U && (k==32||k==64))   vectorKey = 50000U + k*16U + m;
if (totalOutputs > 256U && totalOutputs <= 512U && ...)   vectorKey = 60000U + k*16U + m;
if (totalOutputs <= 256U && (k == 128U || k == 256U))     vectorKey = 70000U + k*4U + m;
```

反解验证（我按公式算过）：

| key | 反解 | kernel 实例 |
|---|---|---|
| 70513 | `70000 + 128*4 + 1` ⇒ k=128, m=1 | `RunFixedGemvLong<128U, 1U>` |
| 71025 | `70000 + 256*4 + 1` ⇒ k=256, m=1 | `RunFixedGemvLong<256U, 1U>` |
| 60521 | `60000 + 32*16 + 9` ⇒ k=32, m=9 | `RunFixedGemvWide<32U, 9U>` |

入口（`op_kernel/swi_glu.cpp:7100+`）62 个分支，每个分支只有 3 行：

```cpp
if (TILING_KEY_IS(70513)) {
    KERNEL_TASK_TYPE(70513, KERNEL_TYPE_AIV_ONLY);
    RunFixedGemvLong<128U, 1U>(inputX, weight1, bias1, weight2, bias2, output);
    return;
}
```

**收益**：
1. kernel 侧**不读 tiling 结构体**就能知道 shape——tiling 读本身在小 case 上是 μs 级开销（见 v124）。
2. 62 个 case × 3 行 = 186 行，比"一个类 + 20 个 `if`"好维护得多。
3. `KERNEL_TASK_TYPE(key, AIV_ONLY)` 和 key **同一个数字**，改 key 不会漏改核型。

★ 反过来看：key 是有限集合（每个 key 必须有一个 `TILING_KEY_IS` 分支）。
`70000 + k*4 + m` 里 m 只能取 1（`+m` 最多 3），所以这套编码只覆盖 m≤3 的情形，
超出范围的 shape 会落到别的 key。**编码要留"未覆盖"的默认分支**，否则就是未定义行为。

---

## 3. 小 case 的极致：`RunTinyScalar` 用标量、不用向量

`op_kernel/swi_glu.cpp:6890-6940`（D≤4 的 case）：

```cpp
template <uint32_t D>
__aicore__ inline void RunTinyScalar(...) {
    if (GetBlockIdx() != 0U) return;                     // ← 只让核 0 干活
    GlobalTensor<uint64_t> cacheX, cacheW1, ...;
    cacheX.SetGlobalBuffer(reinterpret_cast<__gm__ uint64_t*>(inputX), 1U);
    DataCachePreload(cacheX, 0);                         // ← 5 次预取, 把 5 个输入拉进 L2
    DataCachePreload(cacheW1, 0);  ... (共 5 个)
    float x[D];
#pragma unroll
    for (uint32_t k = 0; k < D; ++k) x[k] = static_cast<float>(gx.GetValue(k));
#pragma unroll
    for (uint32_t n = 0; n < D; ++n) {
        float a = 0.0f, b = 0.0f;
#pragma unroll
        for (uint32_t k = 0; k < D; ++k) {
            a += x[k] * static_cast<float>(gw1.GetValue(n * D + k));
            b += x[k] * static_cast<float>(gw2.GetValue(n * D + k));
        }
        z1.SetValue(n, a + gb1.GetValue(n));
        z2.SetValue(n, b + gb2.GetValue(n));
    }
    SetFlag<HardEvent::S_V>(EVENT_ID0);  WaitFlag<HardEvent::S_V>(EVENT_ID0);
    SiluGateCounter(act, z1, z2, D);
    ...
}
```

**这就是"该用标量就用标量"的样本**：
- `D` 是模板参数，`#pragma unroll` 三层的循环体**完全展开成常量地址**，没有循环开销。
- 5 个 `DataCachePreload` 先打热 L2，后面的 `GetValue` 全命中，延迟从 ~500ns 降到 ~50ns。
- 全部 408 次 `GetValue` 是**串行标量**，但总量只有 `2*D*D + 4D`（D=4 时 48 次），完全可以接受。
- 向量部分只做最后 4 个元素的 SiLU + Cast——用 DMA 反而更贵。

对应我方：D=1 的 case 我方走的是完整向量路径（`ProcessTinyT6`），
`InitBuffer` 2 条 + 队列 + 事件，**固定开销 > 计算本身**。

★ 判据：`计算量 < 一次 DMA 建立的固定开销` 时，标量 + 预取比向量快。这个门限大约是 **D≤8、输出≤16**。

---

## 4. 16 列 GEMV：一次 `Mul`+`WholeReduceSum` 同时算 g 和 u

`op_kernel/swi_glu.cpp:6956-6981`：

```cpp
LocalTensor<half>  wh(VECCALC,    0U, 2048U);
...
DataCopyPad(wh,        gw1, {1U, 16U*D*2U, ...}, pad);   // W1 的 16 行
DataCopyPad(wh[16U*D], gw2, {1U, 16U*D*2U, ...}, pad);   // W2 的 16 行紧接其后
DataCopyPad(xh, gx, {1U, D*2U, ...}, pad);
Cast(wf, wh, CAST_NONE, 32U*D);                          // 一次 cast 32 行
Cast(xf, xh, CAST_NONE, D);
Cast(bf, bh, CAST_NONE, 32U);
Mul(prod, wf, xf, static_cast<uint64_t>(D), 32U,
    {1, 1, 1, D/8U, D/8U, 0});                            // ← 32 repeat, x 的 repStride=0 即广播
WholeReduceSum<float>(z, prod, static_cast<int32_t>(D), 32, 1, 1, D/8U);  // 32 行同时归约
Add(z, z, bf, 32U);
SiluGateCounter(act, z, z[16U], 16U);                     // z[0..16)=g, z[16..32)=u
```

**三个关键点**：
1. **W1 和 W2 拼成一个 32 行的矩阵**（`wh` 和 `wh[16*D]`），所以 `Repeat=32` 一次吃完两个投影。
   否则要两次 16-repeat，指令数翻倍、且第二次还要重设 mask。
2. **`{1,1,1, D/8U, D/8U, 0}` 最后一个 0 是 `src1RepStride`** ⇒ x 被广播。
   省掉"把 x 复制 16 份"的搬运（我方 `swi_glu.cpp` 的 `xr/b1r/b2r` 三槽就是在做这件事）。
3. **`WholeReduceSum` 的 `repeat=32` + `dstRepStride=D/8`**，一次归约出 32 个点积。

对照我方 `ProcessColTile`（`:265-283`）：逐列 `for`，每列一次 `DataCopyPad` + `Cast` + `Mul` + `ReduceSum`。
16 列 = 64 条指令；他 = 4 条。

---

## 5. 切核：`core / (D/16)`, `(core % (D/16)) * 16`

`op_kernel/swi_glu.cpp:6945-6948`：

```cpp
const uint32_t core = GetBlockIdx();
if (core >= D * ROWS / 16U) return;                    // ← 多余的核立刻退出，不读任何元数据
const uint32_t row = core / (D/16U), col = (core % (D/16U)) * 16U;
gx.SetGlobalBuffer((__gm__ half*)inputX + row*D, D);
gw1.SetGlobalBuffer((__gm__ half*)weight1 + col*D, 16U*D);   // ← 每个核只看自己那 16 行 W
go.SetGlobalBuffer((__gm__ half*)output + row*D + col, 16U);
```

**两级切分**：行（`row`）× 16 列块（`col`）。d=128 ⇒ 8 个列块；d=256 ⇒ 16 个列块。
m=1 时 8/16 个核并行，每核只搬 `16*D` 个 W 元素。

**这与我方最本质的差别**：我方 `blockDim = min(coreNum, m)`，m=1 ⇒ **1 核**，
另外 39 个核直接 `return`，等于花 40 核的钱买 1 核的算力。
他 m=1 时用 8~16 核，**同一条指令流被复制到 8~16 个核上，时间直接除 8~16**。

★ 这一条与 shape 无关，纯架构选择，任何 GEMV/小 M 场景都该这么做。

---

## 6. host 侧：30 道资格闸门 + 兜底链

`TilingFunc`（`:427-670+`）的结构：

```
校验 shape/dtype
  ↓
① key32:  k∈[65,256] && totalOutputs<=512 && ub>=128K  && 排除(k=128&&out<=256) && 排除(k=256&&m=1)
② 向量族: n==1 (标量) 或 n<=256 && ub>=128K &&
          (out<=512 || (k<=16 && (out<=2048 || (n<=2 && out<=8192))))
          → 再按 k 分 key 7(lean) / 8(lean64) / 3(d=1) / 1(向量) / 12(单块) / 11+核数 / 16~19(非整除 K)
          → 再按 m/k/out 覆写成 4000+k / 5000+k / 50000+ / 60000+ / 70000+
③ cube 候选: selectedCap=16 当 (k∈[64,256] && m<=512 && n<=256 && MAC∈[2M,128M) && out<2M)
             GenerateCubeTiling 试 4 组参数（PREFERRED_BASE_N → ALTERNATE → 双 PREFERRED → 全 -1）
④ 后续 20+ 个 key（4/5/9/31/35/40/43/52/65/66-68/185/189/190）逐条覆写
```

**每个 `if` 都带实测注释**，例如 `:641-644`：

```
CAP16: short-K small/mid grids (m<=512, n<=256) measured faster on 16 workers
than on 24 (e.g. 512x256: 18.6 -> 12.9 local); the same grid on 24 workers
loses to descriptor/latency overhead.
```

`:545-548`：

```
Large d=1 batches gain from the wider AIV set: at 2^20 outputs 40 AIVs measured
-7.4% versus 32, while 48 regressed (launch and bandwidth saturation).
```

**这两个数字直接可用**：
- `m<=512, n<=256` 的 cube 网格，**16 核优于 24 核**（18.6μs → 12.9μs）。
- d=1 大批量，**40 AIV 优于 32（-7.4%），48 反而退化**（启动 + 带宽饱和）。

### 6.1 官方库什么时候输：他自己写清楚了

`tiling_key_swi_glu.h:74-82`：

```
v132: 精化 slab 引擎在 k=1024 宽 K 类也赢 (4096x1024: 170 vs 250 local, 2048x1024: 88 vs 96),
      所以只把 k>1024 粗 M 形状 (以及 k>=2048) 排除在外
v134: 自动选择, 除了 (m>=4096 && k>512 && k!=1024)、(m>=2048 && k>1024) 和 k>=2048 ——
      这些形状 MatmulImpl MDL 仍然赢
```

★ **这是"官方 vs 自研"的边界表**：自研 Mmad 引擎赢在 `k<=1024` 且 `m` 不太大；
`k>=2048` 或 `m>=2048,k>1024` 时官方库赢。他不是"无脑不用官方"，是**算出了分界线**。

---

## 7. 一条容易被忽略的硬约束：每核至少 2 个 task

`tiling_key_swi_glu.h:51-54`：

```
v127 (host): for MAC >= 200M shapes the host refines cvTaskM/N (split N then M
into 16-aligned halves, tails >= 16) until every core holds at least two task
rounds -- with one task per core the AIC and its paired AIV ran strictly one
after the other (measured -8~12% once split).
```

**原理**：MIX 模式下 AIC 算完一块 → 通知 AIV 做 epilogue → AIV 做完 → 通知 AIC 取下一块。
如果每核只有 1 个 task，这个握手只有一次，**AIC 和 AIV 全程串行**，混合架构退化成单架构。
给每核 ≥2 个 task，AIC 的下一块才能和 AIV 的 epilogue 重叠。

★ 这条可以直接解释我方某些 cube case 为什么"上了 Cube 却不变快"。
**判据：`tasks_per_core >= 2`，否则拆 task 网格（先拆 N，再拆 M，tail>=16）。**

---

## 8. 与我方差距清单

| # | 差距 | 我方 | 他 |
|---|---|---|---|
| 1 | 切核维度 | `min(coreNum, m)`，m=1 用 1 核 | 行 × 16 列块，m=1 用 8~16 核 |
| 2 | key 语义 | 0 个 key，35 处运行时形状比较 | 62 key，**key=形状编码**，kernel 不读 tiling |
| 3 | GEMV | 逐列循环，64 条指令 | w1/w2 拼 32 行 + 广播 Mul + 32-repeat 归约 = 4 条 |
| 4 | 小 case | 向量路径 + 2 条 InitBuffer | `RunTinyScalar`：标量 + 5 次 `DataCachePreload` + 全展开 |
| 5 | 迭代记录 | memory 里散落 | 126 版变更日志，**每版一行 + 实测百分比 + 对比基线** |
| 6 | 官方边界 | 全信或全不信 | 明确列出"自研赢的区间"和"官方赢的区间" |
| 7 | cube 网格 | 每核 1 个 task | 强制 ≥2 个 task（实测 -8~12%） |
| 8 | EVENT_ID | 混用 | 每个 pipe pair 独占区间（跨 pair 共用触发 MPU fault） |
| 9 | tiling 读取 | 整结构体拷 | 只读 8 个标量（v124 实测：整拷会拖死标量管道） |

**最该抄的三条**：
1. **按 16 列切核**（`core/(D/16)`, `(core%(D/16))*16`）——唯一"换维度"的改动。
2. **w1/w2 拼成一个 32 行矩阵 + 广播 Mul**——省一半指令。
3. **每核至少 2 个 task**——MIX 架构不退化的前提。

**不该抄的**：62 个 key 的规模。他的 case 固定且提前知道；我方应做成 6~8 条主干 + 编码式 key。
