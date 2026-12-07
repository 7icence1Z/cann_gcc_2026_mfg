# 05 · MuskPan 系（GNU / MARS）· SwiGLU：**host 侧解析式搜索 tiling** + 官方库打假

> 读的文件：`GNU_MuskPan/op_host/swi_glu_tiling_search.h`(**231 行全文**)、
> `MARS_MuskPan/op_host/swi_glu_cube_tiling.h`(**114 行全文**)、
> `GNU/op_kernel/swi_glu.cpp`(638，读了结构+主计算)、`MARS/op_kernel/swi_glu.cpp`(1030，核对了增量)
> 说明：两份 kernel 行相似度 **0.760**（我用 difflib 算的），MARS = GNU + cube 路径。
> 这两个是同一队（都叫 MuskPan）的两份提交，**当作一份读**。

---

## 0. 一句话结论

**这两份的价值不在 kernel，在 host：**
① GNU 用**解析代价模型 + 精度模型**在 host 上搜 tiling（不是硬编码 shape 表）；
② MARS 把**官方 tiling API 的四种坑**逐条写成校验和注释，并给出"验证过所以安全"的边界。

---

## 1. GNU：解析式 tiling 搜索（比 shape 表更通用）

`op_host/swi_glu_tiling_search.h:60-63` 开头就把模型写清楚了：

```
选切分参数：列块 nj、行块 mb、K 块 kPad。代价模型为 GM 访问字节数的近似值：
  W1/W2: 每个行块都要把 nj x d 的权重切片读一遍 => 4*d*d*ceil(m/mb)
  x    : 每条输入行按列块重复读 => 2*d*m*ceil(d/nj)
另加每次 DataCopyPad 的固定开销惩罚，避免切得过碎。
```

实现（`:129-134`）：

```cpp
double passes  = (m + mbBest - 1) / mbBest;
double colPass = (d + njTry - 1) / njTry;
double cost = 4.0 * d * d * passes + 2.0 * d * m * colPass;
uint32_t nkb = (d + kc - 1) / kc;
double calls = passes * nkb * (2u * njTry + mbBest);
cost += calls * 64.0;            // ← 每次搬运的固定开销折算成 64 字节
```

**三处工程智慧**：

1. **`calls*64` 这一项是"防止切太碎"的正则化**。纯字节模型会推荐"越小越好"，
   但每次 `DataCopyPad` 有 ~百 ns 固定开销。`64` 就是这个开销的字节当量。
   ★ 我方从来没有这个项，所以 `chunk` 一旦调小就变慢，只能靠试。
2. **`mb` 用二分求"UB 装得下的最大行块"**（`:110-123`），不遍历。
3. **约束 `kPad | dPad`**（`:92`）：

```cpp
if (kc > dPad || kc > SWI_GLU_KPAD_MAX || (dPad % kc) != 0) continue;
// 关键约束：kPad 必须整除 dPad。这样最后一个 K 块的 rightPadding = dPad - d <= 15
// （DataCopyPad 的 rightPadding 上限为 16）
```

★ 这是 `DataCopyPadExtParams.rightPadding` 是 **uint8 且上限 16** 的直接后果。
我方 `swi_glu.cpp` 里 `static_cast<uint8_t>(dAlign - d)` 就是这个值——但**没有"必须 ≤15"的断言**。
`d` 与 `dAlign` 相差永远 ≤15（因为 dAlign=align16(d)），所以运气好没炸。**换一个对齐粒度就会炸。**

### 1.1 精度优先的决策（最值得抄的一段）

`:71-76` 的注释：

```
每个 kPad 各留一个"该 kPad 下代价最小"的候选，最后统一做精度优先决策。
精度依据（补偿累加）：跨 K 块的顺序累加误差已被 Knuth TwoSum 消掉，残余误差
只剩"每块内部归约的误差"，其总量 ∝ sqrt(块数 * 单块误差方差) ∝ sqrt(d * kPad)，
故 kPad 越小主路径越准（kPad=256 时甚至只有 1 个块，补偿无从发挥）。
代价模型里 kPad 只通过每次搬运的固定开销（calls*64）影响成本，差异通常在
几个百分点以内，所以"成本接近最优时优先取小 kPad"几乎不牺牲吞吐。
```

决策代码（`:154-163`）：

```cpp
for (int i = 0; i < 5; ++i) {           // kCands = {16,32,64,128,256} 升序
    if (best[i].cost <= costMin * 1.35) { pick = i; break; }   // ← 1.35 倍容差带
}
```

**这是"性能—精度双目标"的正确写法**：不是加权求和（权重没法定），
而是**"成本在最优 1.35 倍以内，取精度最好的那个"**。

★ 这一招可以直接搬到任何"有补偿累加/有分块归约"的算子：
先按性能筛出容差带，再在带内按精度选。**我方从来没有把精度当决策变量，只在 WA 之后回头修。**

### 1.2 UB 预算函数化

```cpp
inline uint64_t SwiGluUbBytes(uint32_t nj, uint32_t mb, uint32_t kPad, uint32_t d);
constexpr uint32_t SWI_GLU_UB_RESERVED = 16 * 1024;   // 框架占用预留
constexpr uint32_t SWI_GLU_TMP_RESERVE  = 32 * 1024;  // Pattern ReduceSum 临时空间预留
```

UB 用量写成**关于 (nj, mb, kPad) 的纯函数**，搜索时反复调用。
我方是"在 Init 里硬写一串 `InitBuffer`，靠人脑估算总量"。

---

## 2. MARS：官方 tiling API 的四种坑（"官方不一定好"的铁证）

`op_host/swi_glu_cube_tiling.h:71-101`，原文注释：

```cpp
// 严格校验返回的 tiling：MultiCoreMatmulTiling 对某些形状会返回 rc==0 但未填结构体
// （CPU 实测 d=8192/d=4096 等 K 很大的形状），因此必须逐字段确认可用。
if (t.M != m || t.N != d || t.Ka != d || t.Kb != d) return -5;
if (t.singleCoreM <= 0 || ... || t.baseK <= 0)      return -3;

// 注意：**不校验 singleCoreM <= m，也不校验 singleCoreN <= d**。
// MultiCoreMatmulTiling 对 tiny-M 形状会把 singleCoreM 抬到 baseM（实测 M<=16、N=8192 时
// scM=16 > M、scN=N/dim，即把切分全放在 N 维上）；对非 16 倍数的 N 也会把 singleCoreN/baseN
// 向上取整到 16 的倍数（d=177 → scN=192、d=13 → scN=16）。这对我们是安全的：kernel 侧每个
// tile 都先取 mT = min(scM, M-mOff)、nT = min(scN, N-nOff) 再 SetSingleShape ...
// （已用 MM-only 通道逐位验证：m<16 与 scN>d 两类形状的 z1/z2 与 fp16 参考位一致，
//   说明 fixpipe 没有溢出到相邻行列）。

// singleCoreK 必须等于完整 K，否则需要自己做 K 累加。
if (t.singleCoreK != d) return -7;

const uint32_t nTile = (d + scN - 1) / scN;
const uint32_t mTile = (m + scM - 1) / scM;
if (dim < nTile * mTile) return -6;   // tile 数超过启动核数，会漏算 ⇒ 回退
```

**四条坑，逐条都是"官方 API 的隐式行为"**：

| # | 官方行为 | 后果 | 他的防御 |
|---|---|---|---|
| 1 | 大 K 时 `GetTiling` **返回 0 但结构体没填** | 用未初始化值去 `MmSize` → 随机挂死/WA | 逐字段比对 `M/N/Ka/Kb` 与入参，不符就回退 |
| 2 | tiny-M 时 `singleCoreM` 被**抬到 baseM**（scM > M） | 按 scM 布局 UB 会越界 | kernel 侧 `mT = min(scM, M-mOff)` |
| 3 | 非 16 倍数 N 时 `singleCoreN/baseN` **向上取 16**（d=177→192） | UB 行距算错 → 读到脏数据 | epilogue 按 `align16(cc)` 作 UB 行距；并**逐位验证 fixpipe 没溢出** |
| 4 | `singleCoreK != K` 时需自己 K 累加 | 少加一段 → 系统性偏小 | 直接 `return -7` 回退到别的路径 |

**还有一条最狠的**：`dim < nTile*mTile` ⇒ **tile 数超过启动核数会漏算**。
这说明他用的是"每核一个 tile"的静态网格，核不够就静默少算——所以必须显式检查。

★ **这条注释的价值 > 整个 kernel**：它把官方库的四个隐式契约写成了可检查的断言。
我方 `swi_glu.cpp` 用官方 `MatmulImpl` 时**没有任何一条这样的校验**，
所以一旦 `GetTiling` 返回半填结构体，就是无从排查的 WA。

---

## 3. kernel 侧（两人共同的骨架）

GNU/MARS 的 kernel 是标准的"cube 出 C → 向量做 epilogue"：
`SetTensorB(w, true)`（W 行主序当转置用）、`SetSingleShape(rows, cols, k)`、
`IterateAll(workspace)`、再从 GM 读回来做 `+bias → silu → *u`。

与 xju 同构（见 `04_xju_aodebiao_SwiGLU.md` §5），差别只在缓冲大小和 epilogue 分块：
`CUBE_EPI_ROWS=32` / `CUBE_EPI_COLS_MAX=128`（`:26-27`）——**epilogue 按 32×128 分块**，
每块 `32*128*2B = 8KB`，两块 ping-pong 就是 16KB，剩下全留给 reduce 临时区（32KB）。

MARS 比 GNU 多出来的 400 行主要是 cube 路径 + 对应的 epilogue 分支。

---

## 4. 与我方差距

| # | 差距 | 我方 | 他们 |
|---|---|---|---|
| 1 | tiling 决策 | 硬编码 shape 分支 / 拍脑袋 chunk | **解析代价模型 + 二分 + 1.35× 容差带** |
| 2 | 搬运固定开销 | 没有这一项 | `calls*64` 正则化，防止切太碎 |
| 3 | 精度决策 | WA 之后回头修 | **精度当决策变量**：容差带内取最小 kPad |
| 4 | UB 预算 | 人脑估算 + 运行期占位 | `SwiGluUbBytes(nj,mb,kPad,d)` 纯函数 |
| 5 | 官方 API | 直接用，不校验 | 4 条校验 + 逐位验证过的安全边界 |
| 6 | `rightPadding` | 靠 align16 侥幸 ≤15 | 显式约束 `kPad \| dPad` |

**最该抄的三条**：
1. `calls*64` 这个"搬运固定开销当量"——它让 tiling 搜索不会选出碎片化配置。
2. **"成本 ≤1.35× 最优则选精度最好"**——双目标决策的标准写法。
3. **拿到官方 tiling 后逐字段校验**——尤其"返回 0 但没填"这一条。

---

## 5. 顺带一条可复用的判据

MARS 的 `return -7`（`singleCoreK != K` 就回退）说明：
**当官方 tiling 给出的 `singleCoreK < K` 时，你必须在自己的 kernel 里做 K 累加**，
否则只算了一段。我方若哪天发现"结果系统性偏小但 shape 全对"，第一个该查的就是这个。
