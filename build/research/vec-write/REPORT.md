# 写侧改批量写（`DataCopy`）可行性研究

> 子代理 `vec-write` · 目标包 `D:\cann_gcc_2026_mfg` · 2026-11-19
> 唯一交付物。**没有提交、没有改任何 `ops/` 文件、没有碰 `tools/`**。
> 所有实测数字都是**本地**（g++ 15.2.0 / `python -B`）跑出来的，脚本与输出在
> [`build/research/vec-write/scratch/`](scratch/)。

---

## 0. 结论摘要（先读这一节）

**一句话**：把「每槽 2 次标量 GM 写」换成「UB 暂存 + 每块 2 次 `DataCopy`」在**算术上是逐字节安全的**，
在**语义上不需要改多核归属**（现方案的快路已经是「整查询归一个核」），
在**收益上是一个待测的赌注**——本地证据支持它在用例 1/7 上是 1.5×–4.5×，在用例 3–6 上只有 1.05×–1.5×，用例 4/5 的 270×/518× 缺口**大概率不是写侧买单**。

| 判据 | 结论 | 证据 |
|---|---|---|
| `DataCopy` 能搬 `int64` 吗 | **能**。`count` 是元素数；`count*8 % 32 == 0` 时是精确搬运，否则**向下取整 ⇒ 静默丢数据** | [`docs/research/vector_api.md`](../../../docs/research/vector_api.md) L99–106；v302 真机编译通过（`DataCopyPad` int64） |
| 两行能不能一次搬 | **不能合成一次**。`row0[i*K..+K)` 与 `row1[i*K..+K)` 相隔 `E` 个元素 ⇒ **每块恰好 2 次 `DataCopy`**（已经是理论下界） | 布局算术，§3 |
| 要不要改多核归属 | **不用**。`off==0 && k%8==0` 的快路里 `a0=0,b0=e,a1=0,b1=e` ⇒ 每槽恰好一个核、每条查询整条归一个核 | `partsim`：600 个快路组合 **miss=0 dup=0 share=0 split=0** |
| 有没有尾巴要补 | **没有**。核内槽数 `= (q1-q0)*K ≡ 0 (mod 8)` ⇒ 每次 flush 都是 8 槽（64 B）的整数倍 | `bitsim` 不变量 1/2 在 108 次比对里没被触发过；故意违约（cap=12）当场 FATAL |
| 双缓冲能不能和扫描重叠 | **能**，且不需要动扫描：`Flush()` 里 `SetFlag<S_MTE3>`→`DataCopy`→`SetFlag<MTE3_S>` 立即返回，**下一块开始前**才 `WaitFlag<MTE3_S>` | §6 |
| UB 够吗 | 够。`Lc=4096` 槽（两行×双缓冲）占 **128 KB**；`Lc=1024` 只占 **32 KB** | §5 |
| 本地能验到什么程度 | **只能验算术**：`[CORE]` 段被 hostsim 抠出来编译时**根本看不到 DMA 代码**（见 §7.1）⇒ 对齐/时序/竞争本地一律看不见 | §7 |
| 值不值得发一炮 | 值得，但**只能当仪器**：它是唯一能把「写侧占比」测出来的手段（1 发 bit-exact，8 格全回） | §9 |

**最重要的一句风险**：`precision` 只有 1.0 才算过，而**写侧改错一定掉 precision**（不是崩就是错值）⇒
这个改动是「**要么 8/8 全绿，要么当格红**」的开关，不存在"静默变快"的中间态。这反而是好事，见 §9。

---

## 1. 现场：要改的那两行

`ops/radius/v324-nospin/op_kernel/radius.cpp`，`[CORE]` 段内：

```cpp
// radius.cpp:188-193（v324 现状）
__aicore__ inline void RadiusPut(__gm__ int64_t *o0, __gm__ int64_t *o1, int64_t s,
                                 int64_t vi, int64_t vj,
                                 int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (s >= a0 && s < b0) { o0[s] = vi; }     // ← 标量 GM 写 ①
    if (s >= a1 && s < b1) { o1[s] = vj; }     // ← 标量 GM 写 ②
}
```

含义：槽 `s = i*K + c`，`row0[s] = i`（查询号）、`row1[s] = j`（邻居号），空槽两行都写 `-1`。
每条查询**恰好** `K` 个槽，`c` 从 0 到 K-1；命中写 `(i,j)`，剩下的空槽写 `(-1,-1)`。

写侧总量（全核合计）：`2*m*K` 次标量 GM 写。
用例 1（`m*k == 2400`）⇒ **4800 次**；若用例 4 的 `m*K` 是 10⁶ 量级 ⇒ **2×10⁶ 次**。

扫描代码有一个性质，本方案的整个前提都建在它上面，**已机器验证**：

> **`RadiusScanQuery` 对一条查询的 `K` 个槽是按 `c` 严格升序、每槽恰好写一次。**
> 命中段 `RadiusPut(slot+cnt, ...)` 之后是补齐段 `for (c=cnt; c<k; ++c) RadiusPut(slot+c, -1, -1)`，
> 四类分支（v313 探针三区 / 回绕两段 / `seg` 批内 / 空批）全部满足。
> 证据：`bitsim` 在**每一槽**上都断言了「槽号只能等于 `cur` 或 `cur+1`」，108 次比对没有一个违例（§7.2）。

---

## 2. Q1：`DataCopy` 搬 `int64` 的行规

### 2.1 接口与单位

```cpp
// 本地拷贝（UB → UB）与 GM↔UB 都是这一个签名，count 的单位是**元素个数**
template <typename T>
void DataCopy(const LocalTensor<T> &dst, const GlobalTensor<T> &src, uint32_t count);
template <typename T>
void DataCopy(const GlobalTensor<T> &dst, const LocalTensor<T> &src, uint32_t count);
```

三条硬性质（[`docs/research/vector_api.md`](../../../docs/research/vector_api.md) L99–106 已核对 CANN 9.0.0 文档）：

1. **`count` 是元素数，不是字节数。** 内核对 `count * sizeof(T)` 取整到 **32 B**，多余部分
   **不搬**（既不是报错，也不是向上补齐）。
   ⇒ 对本方案意味着 `count * 8 % 32 == 0 ⇔ count % 4 == 0`，即 **`count` 必须是 4 的倍数**，
   否则尾部 `count % 4` 个 `int64` 静默丢失。本方案取 `count % 8 == 0`（更紧，凑 64 B）。
2. **`LocalTensor` 侧地址必须 32 B 对齐。** `pipe.InitBuffer` 分配的 TBuf 天然满足；
   但用 `t[i]` 取子张量当源时，**元素偏移 `i` 必须是 4 的倍数**（`i*8 % 32 == 0`）。
3. **Global Memory 侧没有对齐要求**（`D900:0004` 表 2，与 UB 相反）。
   ⇒ GM 的起址不必对齐，只有**长度**要对齐——这条是本方案能用的关键。

`DataCopyParams{blockCount, blockLen, srcGap, dstGap}` 里的三个长度字段单位是 **32 B 的 DataBlock**
（不是字节也不是元素），做不了按字节的步长；本方案不用它（见 §2.3）。
`DataCopyPad` + `DataCopyExtParams{blockCount, blockLen(字节), srcStride, dstStride, rsv}`
确实能按字节搬，但它自己也要求 `blockLen*blockCount + leftPad + rightPad` 是 32 B 的倍数，
而且多一次 pad 开销——**我们不需要它**。

> **v302 的教训**：`ops/radius/v302-multibatch-dma` 用了 `DataCopyPad`，`blockLen = used_*8`，
> `used_` 是任意值（不保证 32 B 倍数）。那个包真机编译通过、TP1 Pass，但它的 DMA 路径
> 在 8 个用例上**一次都没执行过**（`seg==false` 的判据把它整段关掉了）⇒ 那个包**不能**用来
> 证明「int64 的 `DataCopyPad` 在非 32 B 长度上是对的」。本方案避开这个问题：**长度恒 64 B 的整数倍**。

### 2.2 `row0`/`row1` 的 `K` 个 `int64` 能不能装进一次 `DataCopy`

**不能。** 两段在 GM 里的距离是

```
&row1[i*K] - &row0[i*K] = E 个 int64 = 8*m*K 字节
```

`DataCopy` 只能表达「起点 + 连续 count 个元素」，或者「blockCount 个 blockLen、步长是 32 B 的整数倍」。
我们的步长是 `8E` 字节，`8E/32 = E/4` 个 DataBlock——**只有当 `E%4==0` 时**才是整数 DataBlock，
可以用一次 `DataCopyParams{blockCount=1, ...}`？不行：`row0` 与 `row1` 各自连续 `K` 个，
如果用 `blockCount=2, blockLen=K*8/32, srcGap = E/4 - K*8/32`，那是**两个 block 一次发**，
本质仍是两次搬运，而且 `blockLen` 是 16 位字段（`K*8/32 ≤ 65535` ⇒ `K ≤ 262140`，够用），
但 `srcGap` 必须非负且 `E ≥ K`…这能省一次 `DataCopy` 指令（不是一次事务）。

**结论：不值得。** 每条查询/每块的最优就是 **2 次 `DataCopy`**，这就是理论下界（两个不相邻的目标区间）。
这也正好是「2K 次标量写 → 2 次 DMA」。

### 2.3 尾部（非 32 B 整除）怎么处理

按设计**不会出现**（§4 证明核内槽数恒为 8 的倍数）。但如果将来放宽门控到 `K%4==0`
或改成"按查询逐条 flush"（`K` 不是 4 的倍数），就必须处理尾巴。三种正确写法，按推荐度排序：

```cpp
// (a)【推荐】把尾巴摊给"同一次 flush"的上一段：让每次 flush 的长度恒为 4 的倍数
//     —— 即 cap 取 4 的倍数，且核内总槽数是 4 的倍数（本方案已保证）。
// (b) 向下取整搬 + 尾部剩余 count%4 个槽改回标量写
const int64_t n4 = used & ~3LL;                 // 32 B 整
if (n4 > 0) { DataCopy(dst, src, (uint32_t)n4); }
for (int64_t t = n4; t < used; ++t) { dstGm[base + t] = ub[t]; }   // 最多 3 个槽
// (c) Duplicate 补齐 + DataCopyPad：把 buffer 的 used..used+3 填成 (written-value) 再发
//     —— 不行！补齐位会被**真写进 GM**，越过本核边界去覆盖别的核/别的行，数据竞争。
//     只有在 used 到区间末尾（本核最后一槽）时才能这么干，而且最后 32 B 会写到 out 之外。
```

**`(c)` 是坑**：`Duplicate` 按 32 B 落盘、`DataCopy` 按 32 B 取整，两个"多写一点没关系"的假设
在 GM 边界上都会变成**踩别人**。上一届的 `ACL error 507035` 就是这么来的。**本方案一次都不用。**

---

## 3. Q2：我们的写布局

`out` 是 `int64`、`(2, E)`、行主序，`E = m*K`；`args.o1 = args.o0 + E`。
一条查询 `i` 在**两行各占一段连续 `K` 槽**：

```
row0:  out[0*E + i*K .. i*K + K)
row1:  out[1*E + i*K .. i*K + K)
```

所以一个核如果负责查询区间 `[q0,q1)`，它要写的 GM 是**两个连续区间**：

```
A = [q0*K, q1*K)       在 row0 里
B = [E + q0*K, E + q1*K)  在 row1 里
```

⇒ **每块 2 次 `DataCopy`**，一次覆盖 `(q1-q0)*K` 个槽。块切得越少、每次 burst 越大越好；
因为 UB 装不下全部，所以每块 = `Lc` 槽，共 `2*ceil(nslots/Lc)` 次 DMA。

### 3.1 伪代码（可直接抄）

```cpp
// ===== 1) 在 [CORE] 段内新增：写策略（纯 C++，hostsim 能编） =====
struct RadiusDirectSink {                       // 默认策略 = 今天的行为，逐字节不变
    __gm__ int64_t *o0; __gm__ int64_t *o1;
    int64_t a0, b0, a1, b1;
    __aicore__ inline void Put(int64_t s, int64_t v0, int64_t v1) const {
        if (s >= a0 && s < b0) { o0[s] = v0; }
        if (s >= a1 && s < b1) { o1[s] = v1; }
    }
};
template <int DD, bool FP16, class SINK = RadiusDirectSink>
__aicore__ inline void RadiusScanQuery(SINK &sk, int64_t i, ...) {
    ...
    sk.Put(slot + cnt, i, j);      // 替换原来的 RadiusPut(o0,o1,...)
    ...
    for (int64_t c = cnt; c < k; ++c) { sk.Put(slot + c, -1, -1); }
}
```

```cpp
// ===== 2) 在 [CORE-END] 之后新增：批量写策略（AscendC 依赖只在这里） =====
class RadiusBurstWriter {
public:
    // lc = 一张暂存区能放多少槽；必须 lc % 8 == 0（§4.3 的不变量）
    __aicore__ inline void Init(__gm__ int64_t *o0, __gm__ int64_t *o1, int64_t lc) {
        o0_ = o0; o1_ = o1; lc_ = lc;
        pipe_.InitBuffer(buf_, 4u * (uint32_t)lc * (uint32_t)sizeof(int64_t));  // [张0行0|张0行1|张1行0|张1行1]
        lt_  = buf_.Get<int64_t>();
        lt32_ = lt_.ReinterpretCast<int32_t>();          // 预填用：int64 的 -1 == 两个 int32 0xFFFFFFFF
        evS_[0] = pipe_.FetchEventID(HardEvent::S_MTE3);
        evS_[1] = pipe_.FetchEventID(HardEvent::S_MTE3);
        evD_[0] = pipe_.FetchEventID(HardEvent::MTE3_S);
        evD_[1] = pipe_.FetchEventID(HardEvent::MTE3_S);
        evV_    = pipe_.FetchEventID(HardEvent::V_S);
        cur_ = 0; idx_ = 0; base_ = 0; pend_[0] = pend_[1] = false;
    }

    // 由 sink 调用；s 必须单调（= 上一个 s 或上一个 s + 1）
    __aicore__ inline void Put(int64_t s, int64_t v0, int64_t v1) {
        if (idx_ == 0) { base_ = s; BeginChunk(); }
        lt_.SetValue(Off(cur_, 0) + idx_, v0);
        lt_.SetValue(Off(cur_, 1) + idx_, v1);
        if (++idx_ == lc_) { Flush(); }
    }
    __aicore__ inline void Finish() { Flush(); }

private:
    __aicore__ inline uint32_t Off(int b, int r) const {
        return (uint32_t)((2 * b + r) * lc_);          // 元素偏移；lc_%4==0 ⇒ 32 B 对齐
    }
    // 一张新 buffer 开工：等它的上一轮 DMA 落地 + （可选）整张预填 (-1,-1)
    __aicore__ inline void BeginChunk() {
        if (pend_[cur_]) { WaitFlag<HardEvent::MTE3_S>(evD_[cur_]); pend_[cur_] = false; }
        // ---- 预填变体（v326 才开）：一条 Duplicate 顶掉 K-cnt 次空槽写 ----
        // Duplicate<int32_t>(lt32_[Off(cur_,0) * 2], (int32_t)-1, (int32_t)(2 * lc_));
        // Duplicate<int32_t>(lt32_[Off(cur_,1) * 2], (int32_t)-1, (int32_t)(2 * lc_));
        // PipeBarrier<PIPE_V>();
        // SetFlag<HardEvent::V_S>(evV_);  WaitFlag<HardEvent::V_S>(evV_);   // 向量写 → 标量可见
    }
    __aicore__ inline void Flush() {
        if (idx_ == 0) { return; }
        const uint32_t n = (uint32_t)idx_;
        SetFlag<HardEvent::S_MTE3>(evS_[cur_]);        // 标量管道写的 ⇒ 必须显式 S→MTE3
        WaitFlag<HardEvent::S_MTE3>(evS_[cur_]);
        DataCopy(o0_[base_], lt_[Off(cur_, 0)], n);    // ① row0 段
        DataCopy(o1_[base_], lt_[Off(cur_, 1)], n);    // ② row1 段
        SetFlag<HardEvent::MTE3_S>(evD_[cur_]);        // 只登记，**不在这里等** ⇒ 与下一块扫描重叠
        pend_[cur_] = true;
        base_ += n; idx_ = 0; cur_ ^= 1;
    }
    static constexpr int NBuf = 2;
    TPipe pipe_;
    TBuf<TPosition::VECOUT> buf_;
    LocalTensor<int64_t> lt_;
    LocalTensor<int32_t> lt32_;                        // 仅预填变体用
    __gm__ int64_t *o0_, *o1_;
    int64_t lc_, base_, idx_;
    int cur_;
    int32_t evS_[2], evD_[2], evV_;
    bool pend_[2];
};

struct RadiusBurstSink {                               // 忽略 a0/b0 守卫：快路上它们恒为整行
    RadiusBurstWriter *w;
    __aicore__ inline void Put(int64_t s, int64_t v0, int64_t v1) const { w->Put(s, v0, v1); }
};
```

```cpp
// ===== 3) 调用点：Process() 的快路里（radius.cpp:543-559 那段） =====
const int64_t q0 = m * bid / bn;
const int64_t q1 = m * (bid + 1) / bn;
if (q0 >= q1) { return; }                       // ★ 保留 v324:549-551 这个提前返回
const bool burst = (off == 0) && ((kk & 7) == 0) && (td_.lcSlots >= 8u);
if (burst) {
    RadiusBurstWriter w;
    w.Init(args_.o0, args_.o1, (int64_t)td_.lcSlots);
    RadiusBurstSink sk{&w};
    RadiusRunRange<DD, FP16>(args_, q0, q1, 0, e, 0, e, sk);   // 新增一个 sink 重载
    w.Finish();                                                // 把最后不满的一块打出去（漏了 = 尾部 K 槽全空）
} else {
    RadiusRunRange<DD, FP16>(args_, q0, q1, 0, e, 0, e);       // 今天的标量路，逐字节不变
}
```

> **为什么要 sink 而不是"直接改 `RadiusPut` 的函数体"**：
> `tools/radius_hostsim.py` 只抠 `[CORE-BEGIN]..[CORE-END]` 之间的代码，用**没有 AscendC 头**
> 的 PRELUDE 编译。`RadiusBurstWriter` 一进这个区间，本地门禁当场编译不过。
> 把 DMA 依赖留在 `[CORE-END]` 之后、用**模板参数**（默认 `RadiusDirectSink`）接线，
> 是唯一同时满足「真机能用」和「hostsim 照旧」的做法。
> hostsim 走默认模板参数 ⇒ **它跑的就是今天那条逐字节不变的路**（S4/S6 不会变红，也不会变绿得更假）。

---

## 4. Q3：多核归属——**不用改**

### 4.1 现方案已经是什么

`Process()` 的归属计算有两条路（`radius.cpp:531-644`）：

```cpp
if (off == 0 && (kk & 7) == 0) {                 // 快路（第 543-559 行）
    q0 = m*bid/bn; q1 = m*(bid+1)/bn;
    s0 = {q0, q1, a0=0, b0=E, a1=0, b1=E};       // ★ 整行、无接缝、无 ph0/ph1
} else {                                          // 慢路（第 560-644 行）
    // ph0/ph1 = 把两行各自吸附到**绝对 64 B 缓存行首**的槽内相位
    // lo0/hi0/lo1/hi1 四端吸附 + 接缝段 s1 由最后一个核整行接管
}
```

快路里 `a0=0, b0=E, a1=0, b1=E` ⇒ **每条查询的全部 `K` 个槽都归同一个核**，
相邻核的槽区间 `[q0*K, q1*K)` 首尾相接、不重叠。
再加上 `K%8==0 ⇒ q*K 恒为 8 的倍数 ⇒ 每条查询的起点落在 64 B 边界上` ⇒ **相邻核不共享缓存行**。

**这正好就是"整查询 burst 写"需要的前提。不需要新的分区方案。**

### 4.2 机器证明（`scratch/partsim.cpp`）

对 `m ∈ {1,2,3,5,8,17,40,75,200,1000}` × `k ∈ {4,8,12,16,24,32,64,128}` ×
`bn ∈ {1,2,3,4,5,7,8,20,40,64}` × `off ∈ {0,8,16,24,32,40,48,56}` 共 6400 个组合，
把 `Process()` 的归属计算**逐行抄成一个纯 C++ 函数**（`part_v324`），然后对每个 8 字节槽数写了多少次：

| 路 | 组合数 | `miss`（没写） | `dup`（写≥2 次） | `share`（≥2 核碰同一 64 B 行） | `split`（≥2 核写同一查询） | 单查询最多几核 |
|---|---|---|---|---|---|---|
| **快路**（`off==0 && k%8==0`） | 600 | **0** | **0** | **0** | **0** | **1** |
| **慢路**（其余） | 5800 | **0** | **0** | **0** | **5140 个组合有 split** | **3** |

两条读数都很重要：

1. **快路已经是「整查询独占」**：600 个组合里没有一条查询被两个核碰过 ⇒ 直接上 burst 写，**零改动**。
2. **慢路恰恰不能用 burst 写**：它为了"不共享 64 B 行"把两行各自吸附到绝对行首，
   代价是**一条查询的 row0 和 row1 很可能落在不同的核上**（最多 3 个核）⇒
   整查询 burst 写会写出**互相覆盖的两个部分区间**（谁后写谁赢，值还不一样，因为 `c` 的归属被切开了）。
   ⇒ **慢路必须保留标量写**。这就是「门控 = `off==0 && k%8==0`」的硬理由。

> 交叉验证：`share=0`（5800 个慢路组合全部零共享行）与第 46 炮 `v273-lineowner` 的
> 「本地 88 行验收零共享行」一致 ⇒ 这个模拟器与当时的验收方法互相对得上，不是自己编的。

### 4.3 不重叠的证明方法（可重跑）

```powershell
cd build/research/vec-write/scratch
g++ -O2 -std=c++17 partsim.cpp -o partsim.exe
.\partsim.exe > partsim_out.txt    # 6400 行明细 + 4 行汇总，exit code 0 = 全绿
```

判据：`miss=dup=share=split=0`。退出码非 0 = 有违反。真实输出摘录：

```
# 快路(miss/dup/share/split 全零)    600 个组合，违反 0 个
# 慢路(miss/dup/share 全零)        5800 个组合，违反 0 个
# 慢路里"单查询被多核写"的组合       5140 个（最多 3 个核写同一查询）
# 拟议(整查询)在快路 600 个组合上违反 0 个
```

### 4.4 门控放宽到 `k%4==0` 行不行

算术上可以：每次 flush 长度 = `Lc*8` 字节 `% 32 == 0` 只要 `Lc%4==0`，每条查询的起点
`off + 8*q*K` 也不需要 64 B 对齐（GM 无对齐要求）。
**但**当 `off != 0` 或 `K%8 != 0` 时，相邻核的边界会落在**同一条 64 B 缓存行内部** ⇒
重新引入 `v273` 之前的「共享缓存行」局面。而那一局面的危害**至今没有被证实**（`v273` 改动后 TP2 只动了 `+0.0125`，在噪声垫内）。
⇒ 保守做法：**第一发只走 `off==0 && k%8==0`**，慢路原样标量。等这条读出来再加宽。

---

## 5. Q4：UB 预算与每块查询数

### 5.1 需求

一次 flush 处理 `Lc` 个槽（两行各一份），双缓冲 ⇒ **4 张 `Lc` 槽的区**：

```
UB 需求 = 4 × Lc × 8 字节 = 32·Lc 字节
```

| `Lc`（槽） | UB 占用 | K=32 时每块查询数 | K=64 | K=128 | 单次 burst（每行） |
|---|---|---|---|---|---|
| 256 | 8 KB | 8 | 4 | 2 | 2 KB |
| **1024** | **32 KB** | **32** | **16** | **8** | **8 KB** |
| 2048 | 64 KB | 64 | 32 | 16 | 16 KB |
| 4096 | 128 KB | 128 | 64 | 32 | 32 KB |
| 8192 | 256 KB | ✗ 超 UB | ✗ | ✗ | — |

UB 总量 192 KB（A2/A3），本 kernel **当前占用 0**。
按本仓惯例「可用 = UB − 16 KB = 176 KB」，`Lc = 4096`（128 KB）仍在预算内，但给后续
「x 点也搬进 UB」留余量的话，**建议首发用 `Lc = 1024`（32 KB）**：

* 8 KB 的 burst 已经远超 DMA 启动开销能感知的尺度（DMA 起一次约几十 ns ~ 百 ns，8 KB 按 40 GB/s 是 200 ns）；
* 用例 1（`m*k=2400`，`bn=min(40,m)` ⇒ 每核 ≈60 槽）**一次 flush 都不用满** ⇒ 每核 2 次 DMA 收工；
* 万一 UB 记账算错，32 KB 也不至于把整个 kernel 顶爆。

### 5.2 `Lc` 怎么选（**host 侧算，tiling 传下去**）

`RadiusTilingData` 是 append-only ABI，加一个字段就行：

```cpp
struct RadiusTilingData {
    uint32_t n, m, d, k, bx, by, isFp16, ignoreSame;
    float r2, r;
    uint32_t spin;
    uint32_t lcSlots;      // ← 新增：0 = 关闭批量写（走标量），否则 = 每次 flush 的槽数
};
```

```cpp
// op_host/radius.cpp 的 tiling 里
const uint32_t k = kAttr;                                  // 属性 k（默认 32）
uint32_t lc = 0;
if ((k & 7u) == 0u) {                                      // 只有 K%8==0 才开
    constexpr uint32_t kUbBytes = 32u * 1024u;             // 4 张 × Lc × 8 B
    lc = kUbBytes / 32u;                                   // = 1024
    if (lc < 2u * k) { lc = 0; }                           // 太小就别开
}
tiling.lcSlots = lc;
tiling.workspace_bytes 仍严格 0；block_dim 仍 = min(num_cores_aiv, m)
```

> `lc` 是不是 `K` 的整数倍**无所谓**。`bitsim` 已经在 `cap=8`（比 `K=128` 小 16 倍，即**一条查询被切 16 次**）
> 到 `cap=4096`（64 条查询一块）的**全部**中间取法上验过逐字节相等。
> 唯一必须成立的是 `lc % 8 == 0`（保证每次 flush 的长度是 64 B 的倍数）。

### 5.3 与 dtype / `d` 的关系

**没有关系**。暂存区只放 `int64` 输出值，与点集是 fp16 还是 fp32、`d=2` 还是 `d=3` 完全解耦
⇒ UB 预算是一个**常数**，不随 `D`/dtype 变。这也是这个方案比"把 x/y 搬进 UB"好做的地方。

---

## 6. Q5：流水——能不能和下一块的扫描重叠

**能，而且不用动扫描代码**。关键只有一句：`Flush()` 里 **`SetFlag<HardEvent::MTE3_S>` 之后不要立刻 `WaitFlag`**，
把等待挪到"下一次要用这张 buffer"的位置（`BeginChunk()`）。

```
时间轴（NBuf = 2）：
  扫描块0 ──> Flush0(发DMA0) ─┬─> 扫描块1 ──> Flush1(发DMA1, 等DMA0完) ─┬─> 扫描块2 ──> Flush2(等DMA1完) ...
                              └─ DMA0 与 块1 的扫描并行
```

### 6.1 三种结构的选择

| 结构 | 适用 | 本方案 |
|---|---|---|
| `TBuf<TPosition::VECOUT>` + 手写 `SetFlag/WaitFlag` | 生产者不是整条 `TQue` 流水（我们是"标量逐槽填 + DMA 批量出"） | ✅ **用这个** |
| `TQue<TPosition::VECOUT, 2>` + `EnQue/DeQue` | 生产是一整个 vector/Tensor 级操作 | ❌ 不行：`EnQue` 隐含的 `V→MTE3` 同步**不覆盖标量管道**（`SetValue` 走 `S` 管道）⇒ 会丢同步 |
| `TQue` + `SetFlag<S_MTE3>` 手工补 | — | 可以，但 `TQue` 的好处（自动 buffer 轮转）我们用不上，还多一层语义 |

**为什么 `EnQue` 不够**（这条容易犯）：`SetValue` / `GetValue` 的 TPosition 是 `S`（标量管道），
不是 `V`。`TQue::EnQue` 做的是 `V → MTE3` 的依赖登记；标量写的数据对 MTE3 **不可见**。
必须显式 `SetFlag<HardEvent::S_MTE3>` + `WaitFlag<HardEvent::S_MTE3>`。
`v302` 的 `RadiusDmaOutput::Flush()` 正是这么写的（`radius.cpp:341-342`），可作先例。

### 6.2 同步点清单（缺一即错，按顺序）

| # | 位置 | 必须做什么 | 漏了会怎样 |
|---|---|---|---|
| 1 | 上一轮 DMA 完成 → 复用这张 buffer | `WaitFlag<HardEvent::MTE3_S>(evD_[cur_])`（首次不用等） | DMA 还没读完就被覆盖 ⇒ **数据错**（最隐蔽的一种，错的值是上一块的内容） |
| 2 | `Duplicate` 预填（若开） | `PipeBarrier<PIPE_V>()` | UB 相邻读写乱序 ⇒ 预填覆盖掉刚写的命中值 |
| 3 | 预填（向量）→ `SetValue`（标量） | `SetFlag/WaitFlag<HardEvent::V_S>` | 标量读到旧值 |
| 4 | 全部 `SetValue` 完成 → `DataCopy` | `SetFlag/WaitFlag<HardEvent::S_MTE3>` | DMA 搬走未写完的 buffer |
| 5 | `DataCopy` 发起 → 该 buffer 下次复用 | `SetFlag<HardEvent::MTE3_S>` | 无法与 #1 配对 |
| 6 | 块内相邻 UB 读写（若有 `Duplicate`/`Adds` 一类） | `PipeBarrier<PIPE_V>()` | 上届「纪律 0」，实测崩到 0.025 s 级 |

### 6.3 需要几个 event id

`evS_[2]`（S_MTE3，每张一个）+ `evD_[2]`（MTE3_S，每张一个）+ `evV_`（V_S）= **5 个**。
用 `pipe_.FetchEventID(...)` 自动分配（`v302` 用法）；若平台 event 池不够，
退化成 1 个 id 也能正确（只是变成"发完就等"的半流水）。

---

## 7. Q6：本地怎么验

### 7.1 先说清楚本地**验不到**什么（最重要的一节）

`tools/radius_hostsim.py` 的机制：用 `[CORE-BEGIN]`/`[CORE-END]` 两个注释把 kernel 切成两半，
**只把中间那段抠出来**，配一个只有 `#define __aicore__` / `#define __gm__` 的 PRELUDE 用 g++ 编译。
⇒ 由此三条必然：

1. **任何 `DataCopy`/`TBuf`/`LocalTensor` 代码都不在 `[CORE]` 里**（v302 就是这么布的）⇒
   **hostsim 永远看不见这个方案的执行路径**。`pre_submit.py` 的 `[S4]`（519/519 契约）与
   `[S6]`（与某一格逐元素全等）**在这个改动上恒定全绿，且不含任何信息**。
2. hostsim 没有 UB、没有 DMA、没有 32 B 落盘粒度 ⇒ 对齐/竞争/粒度一律不可见。
   （hostsim 自己的注释也写了："这只能验证契约与算法，验证不了 UB 对齐 / 32B 写粒度 / 真机时序"。）
3. 想让它至少**编译得过**，写策略就必须用模板参数留一个"纯 C++ 默认值"（§3.1 的 `RadiusDirectSink`）。

**所以本节的本地验证只证明"算术等价"，不证明"真机不炸"。后者只有一发真机能给。**

### 7.2 语义等价：`scratch/bitsim.cpp`（108 次逐字节比对，0 失败）

做法（关键在"没有抄写漂移"）：

1. `scratch/mkcore.py` 从 `v324` 抠出 `[CORE]` 生成两份：
   * `core.inc` — **原样**（对照组 R）；
   * `core_p.inc` — 只把 3 个写点换成宏（不碰任何其它字节）：
     `o0[s] = vi` → `RADIUS_EMIT0(s, vi)`、`o1[s] = vj` → `RADIUS_EMIT1(s, vj)`、
     空槽补齐那次 `RadiusPut(...)` → `RADIUS_EMIT_EMPTY(slot + c)`。
2. `bitsim.cpp` 用**同一个 case 生成器**跑 4 种策略：
   * `MODE 0` 直写 GM（= 今天）—— 用 `-DPRISTINE` 编出来的那个二进制跑，等于对照组 R；
   * `MODE 1` 写暂存区、攒满 `cap` 槽就"发一次 DMA"（`memcpy` 精确 `used*8` 字节）；
   * `MODE 2` 同 1，但按真机 **32 B 向上取整**落盘（演示"多写"的风险）；
   * `MODE 4` 同 1 + 每张 buffer 开工时整张预填 `-1`、空槽**完全不下值**（预填变体）。
3. 三层断言：`R == MODE0`（证明打宏是惰性的）、`R == MODE1`、`R == MODE4`（逐槽比对全 `2E` 个 `int64`）。
4. 硬不变量（每次 flush 都查）：`used % 8 == 0`、`base % 8 == 0`（真机上这两个不成立不会报错，只会**静默踩坏**）。

实跑结果：

```
12 个 case × (A0 + cap∈{8,16,128,4096} × mode∈{1,4}) = 108 次比对，失败 0 次
违约配置(cap=12 槽，非 8 的倍数)：被不变量拦下 OK
单核 e=1088 槽 cap=128   标量写 32 次(预填省下 2144) -> DMA 9 次，17408 字节，最长 burst 1024 B
单核 e=1088 槽 cap=512   标量写 32 次(预填省下 2144) -> DMA 3 次，17408 字节，最长 burst 4096 B
单核 e=1088 槽 cap=4096  标量写 32 次(预填省下 2144) -> DMA 1 次，17408 字节，最长 burst 8704 B
汇总：模式1 标量写 100672 次 -> DMA 2561 次(805376 字节)；模式4 再多省 75760 个空槽标量写
```

覆盖到的情形：`D∈{2,3}`、fp16/fp32、`bx/by ∈ {1,2,3,4}`（`seg` 开/关）、`probe=1`、`bhead=1`、
`bn ∈ {1,2,3,5,7,40}`（单核/多核）、`r=0`（整段 `(-1,-1)`）、空批、`K ∈ {8,16,32,64,128}`、
`cap` 从"一条查询切 16 次"到"64 条查询一块"。

两条定量副产品（对 §8 的收益判断有用）：

* **模式 4 省掉 75% 的标量写**（100672 → 24912）。这就是「预填 + 只写真命中」的价值，
  它**只在高空槽率时有用**：用例 1 的填充率是 `291/2400 = 12.1%`（`v180` 的 `4218 = 2×2109` 双证）⇒ 省掉 88%；
  用例 2/3 的填充率是 `99.375%`（`p = 1 − F/E = 1/160` 直接读出）⇒ 几乎不省。
* 单核 1088 槽的例子：`2176` 次标量写 → `32` 次 + 1 次 DMA（`-98.5%` 指令数）。

### 7.3 MBU/对齐的静态自检

本地没有 UB 模型，能做的是把"设计不变量"变成脚本断言（已做，见 7.2 的硬不变量）。再加一条静态检查：

```python
# 运行期不变量（写进 bitsim，已在跑）
assert used % 8 == 0          # flush 长度是 64 B 的整数倍 ⇒ DataCopy 的 count*8 是 32 B 的倍数
assert base % 8 == 0          # flush 起址 8 槽对齐 ⇒ LocalTensor 子张量偏移 32 B 对齐
assert lc % 8 == 0            # 暂存区容量
assert 4 * lc * 8 <= 176*1024 # UB 预算（4 张）
assert Off(b, r) % 4 == 0     # 子张量元素偏移 ⇒ 字节偏移 % 32 == 0
```

**建议**（本次未做，因为要改 `tools/`）：在 `pre_submit.py` 里加一条 `[S7]`，grep 新 kernel 里
所有 `DataCopy(` / `SetValue(` 的调用点，检查 `count` 形态里是否出现 `k` 之类的非 4 倍数变量。

### 7.4 最小风险的真机试法

见 §9。一句话：**只发 1 发，且 `precision` 必须 8/8 全 1**。
如果是 ARM 侧的语义错（`DataCopy` 长度、对齐、同步），**它会以 "precision 掉到 0.x" 或 "Runtime Error" 的形式立刻暴露**，
不会静默变快——因为输出字节错了就是错了。

---

## 8. 风险清单

按"会不会炸 / 炸得多贵"排序。`★` = 必须在本发里解决，`☆` = 已知但不阻塞。

### 8.1 硬约束类

| # | 风险 | 后果 | 对策 |
|---|---|---|---|
| ★1 | **`DataCopy` 长度不是 32 B 的整数倍 ⇒ 向下取整静默丢数据** | 尾部若干个槽没写 ⇒ `precision` 掉一点点（最难查） | 门控 `k%8==0` + `lc%8==0` + 核内槽数 `=(q1-q0)*K≡0 (mod 8)` ⇒ **长度恒为 8 的倍数**。`bitsim` 硬不变量 1 每次 flush 都查 |
| ★2 | **32 B 落盘不按 `calCount` 截断**（`Duplicate`/向量写侧） | 写穿 buffer，踩坏相邻 UB 区或（若直接写 GM）踩别的核 ⇒ `ACL error 507035` | 暂存区容量取 8 槽倍数、TBuf 由 `InitBuffer` 分配（32 B 对齐）；**预填只写 UB，永不预填 GM** |
| ★3 | `int64` 元素偏移不对齐 32 B | `DataCopy` 源不对齐 ⇒ 未定义/异常 | 4 张区各占 `lc` 槽，`lc%4==0` ⇒ 偏移 `(2b+r)*lc` 恒为 4 的倍数 ⇒ 字节偏移 32 B 对齐 |
| ★4 | **漏 `SetFlag/WaitFlag<HardEvent::S_MTE3>`** | DMA 搬走未写完的 buffer ⇒ 数据错（且**只有并发够强时才偶发**） | `Flush()` 里 S→MTE3 一对，无条件（`v302` 先例）；**不要用 `TQue::EnQue` 代替**（它登记的是 `V→MTE3`） |
| ★5 | **buffer 复用与 DMA 竞争**（漏 MTE3→S 或早等） | 上一块的内容混进这一块 ⇒ 值错，且错得像"扫描结果错了"，极难归因 | `BeginChunk()` 里 `pend_[cur_]` 才 `WaitFlag<MTE3_S>`；`pend_` 初值 false（`FetchEventID` 拿到的 flag 不能在没有 `SetFlag` 的情况下等） |
| ★6 | **`workspace_bytes` 必须仍是 0** | 非 0 ⇒ 实测 **+920~1020 µs** 惩罚，小用例直接归零 | 本方案**不需要任何 GM scratch**（暂存区在 UB）⇒ host 里那行不用动。**改完务必 grep `GetWorkspaceSizes`** |
| ★7 | **编译体积**（模板 sink 会给 `RadiusScanQuery`/`RadiusRunRange` 加一倍的实例化：`D∈{2,3} × fp16∈{0,1} × sink∈{direct,burst}` = 8 个） | 源码 > 390 KB ⇒ 编译超时 ⇒ **全 8 格归零** | 当前 `radius.cpp` 37772 B、整个上传面 4 个文件都很小；sink 只是一个两行的 struct，增量估计 < 3 KB。**改完量字节数**（`radius.cpp` 每 +10 KB 都是安全的，但别把 writer 写成模板） |
| ☆8 | `Lc` 越界（host 给的 `lcSlots` 与 kernel 的 UB 预算不一致） | UB 溢出 ⇒ Runtime Error | host 侧用同一个常量算（32 KB / 8 B / 4 = 1024），kernel 里再加一句 `if (lc > kUbMax) lc = kUbMax;` |
| ☆9 | event id 不够（要 5 个） | 编译错或退化成全串行 | `FetchEventID`；退化版本（1 个 id）照样正确，只是不重叠 |

### 8.2 语义/结构类

| # | 风险 | 后果 | 对策 |
|---|---|---|---|
| ★10 | **慢路不能用 burst 写** | 慢路的一条查询被最多 3 个核写（`partsim` 实测 5140/5800 个组合）⇒ burst 会写出互相覆盖的半区间 | 门控 `off==0 && k%8==0`；慢路原样标量（**连一行都不改**） |
| ★11 | **`off != 0`（`out` 基址不是 64 B 对齐）就没得玩** | 本方案整体失效（退化成今天的标量写，功能正确、性能不变） | 门控里显式带 `off==0`；这是 v324 快路本来就有的条件，**不是新增限制**。若真机 `off != 0`，η 的读数是"没变"，不是"写侧无关"——读数时要区分 |
| ★12 | **空槽预填必须严格等于 `(-1,-1)`** | 少写/写错 ⇒ `precision` 掉 | `bitsim` MODE 4 逐字节验过（12 个 case、4 个 cap）；预填值 = `int32` 的 `-1` = `0xFFFFFFFF`，两个拼起来正是 `int64` 的 `-1` |
| ☆13 | 预填把"命中值"覆盖掉 | 值错 | `BeginChunk()`（预填）必须发生在块内**第一次 `SetValue` 之前**；`Put()` 里 `idx_==0` 分支保证 |
| ★13b | **漏掉 `Finish()`**（扫描结束后最后不满一块没发） | 每核尾部最多 `Lc-1` 个槽全是预填的 `(-1,-1)` ⇒ **看起来"正确地"全空**，`precision` 只掉一点点，极难归因 | `RadiusRunRange` 返回后**立刻** `w.Finish()`（与 `w.Init` 同一个作用域，中间不许有 `return`）；`bitsim` 的 `sim_flush()` 在每次扫描结束后由驱动显式调用一次，已覆盖 |
| ☆14 | `Duplicate` 不支持 `int64` | 编译错 | 用 `ReinterpretCast<int32_t>()` 后 `Duplicate<int32_t>(..., -1, 2*lc)` |
| ☆15 | 最后一块不满：预填写了 `lc` 槽但只 DMA `idx_` 槽 | 无害（UB 里的多余内容不会被搬） | 无需处理；但预填的**字节数**不能超过分配（`lc` 槽正好） |

### 8.3 方法论类（这条最贵）

| # | 风险 | 后果 | 对策 |
|---|---|---|---|
| ★16 | **本地门禁对这个改动零信息**（S4/S6 走 hostsim，看不见 DMA 路径） | "本地全绿" ⇒ 会误以为安全 | 把 §7.2 的 `bitsim` 当成**唯一**的本地证据，并明确它只证明算术；真机必须验 |
| ★17 | **一个改动混了两件事**（暂存 + 预填） | 读数不可归因 | 拆成两发：`v325` = 暂存+DMA（**语义逐字节不变**）；`v326` = 再加预填。第一发的 Δ 就是"写侧占比"的**下界**，且它本身是构造性安全的 |
| ★18 | 加代码惩罚没碰的 shape | 用例 2/8 反而变慢 | 慢路一行不动；快路只换了 `Put` 的实现。逐格与**同夜重交的基线**比（AGENTS §5.5） |

---

## 9. 唯一推荐的那一发（`v325`）与决策表

### 9.1 发什么

只做**暂存 + DMA**（`MODE 1`），**不做预填**（预填留到 `v326`）。
理由：`MODE 1` 的 GM 写入序列与今天**逐字节相同**（`bitsim` 已证），改动面最小，
读出来的 Δ 干净地等于「把 2K 次标量 GM 写换成 2 次 DMA」值多少钱。

改动清单（预计 < 80 行）：

1. `RadiusTilingData` 加 `uint32_t lcSlots;`（append-only，放在 `spin` 后面）。
2. `op_host/radius.cpp`：算 `lcSlots`（§5.2），`workspace_bytes` 仍 0。
3. `op_kernel/radius.cpp`：
   * `[CORE]` 内：加 `RadiusDirectSink`、把 `RadiusPut` 的三处调用换成 `sk.Put(...)`、
     给 `RadiusScanQuery`/`RadiusRunRange` 加 `class SINK` 模板参数（默认 `RadiusDirectSink`）+ 一个带 sink 的重载；
   * `[CORE-END]` 之后：加 `RadiusBurstWriter` / `RadiusBurstSink` 与 `Process()` 里的分支。
   * 慢路（560-644 行）**一个字节不动**。

### 9.2 读数怎么用（预登记）

一发 bit-exact 的包在 `precision=1` 时会回传**全部 8 格的时间**（第 135 炮就是这样拿到基线的）。
与同夜的 `v324` 基线逐格比：

| Δ（逐格） | 结论 | 下一步 |
|---|---|---|
| 全部 `|Δ| ≤ 5%`（在噪声内） | **写侧单价不是瓶颈**（或 `off != 0` 让门没开） | 先排除门（在 host 加一行 `PRINTF`? 不行——禁。用"直接把门改成恒真但慢路也走 burst"会崩，不做）。退而求其次：把 `lcSlots` 强行设 0 的对照组不用发，直接看 §4 的 `off` 推断；然后把火力转到**读侧**（`RadiusDist2` 的 3 次标量 GM 读 → `DataCopy` 搬 x 点到 UB 或 `Gather` 向量化） |
| 用例 1/7 `Δ ≥ 30%`，4/5 `Δ ≤ 10%` | 写侧只在小 shape 上有份量 | 收下 1/7 的收益（`v326` 加预填把 1/7 再压一截），4/5 转读侧 |
| 用例 1/7 **和** 4/5 都 `Δ ≥ 30%` | 写侧确实是主项 | `v326` = 加预填（预期 1/7 再快 1.3–2×），`v327` = 把 `Lc` 加到 4096 + 试 `k%4==0` 放宽门控 |
| 有任何一格 `precision < 1` | 硬件语义没对齐（长度/同步/竞争） | **立刻停**，按 §8 的 1/4/5 三条查；不要在同一发里改两处 |

### 9.3 收益的诚实预期（别按 270× 许愿）

写侧在总时间里的占比，用两个可测量的比值卡住：

```
写元素 = 2*m*K                    读元素 = m*n_eff*D
占比 ≈ 2K*c_w / (2K*c_w + n_eff*D*c_r)
```

`c_w`（标量 GM store）落在一个**很宽的区间**：`eigh` 台账里"裸标量 GM ≈ 34 ns/op"是**串行依赖**的极端值，
而我们的写是两条严格顺序推进的流（store buffer 能合并）⇒ 实际可能在 **2–8 ns**。
`c_r`（标量 GM load）同理。用例 1 的一个自洽拟合是 `c_w ≈ 8 ns, c_r ≈ 0.3 ns`：

```
55.7 µs(实测) ≈ 4800×8 ns(=38 µs) + 60k×0.3 ns(=18 µs)
```

⇒ 用例 1 写侧约占 **68%**，把它压到 DMA 的 ~0.4 µs ⇒ 上界 **≈3.7×**（55.7 → ~18 µs），
但官方 `tbest` 是 7.09 µs（它显然把读侧也向量化了），所以我们能吃到的大概是 **1.5×–3×**。

* 用例 1/7（填充率 12%）⇒ 预填变体还能再省 88% 的写指令 ⇒ **上限最好**；
* 用例 2/3/6（填充率 99.4%）⇒ 预填不省，只有 GM→UB 的单价差 ⇒ **1.05×–1.5×**；
* 用例 4/5 ⇒ **未知**，而且更可能是读侧（`n_eff*D` 很大）⇒ **1.0×–1.5×**。

**一句话**：这条线**打不动 270×/518×**，它是"用例 1/7 的 3 倍 + 一次免费的写侧占比测量"。
真正的 4/5 缺口要等读侧（§9.4）。

### 9.4 同一条路的下一步（不在本报告范围，但共用结论）

`RadiusDist2` 每个候选点做 **D 次标量 GM 读**（`x[D*j]`），与写侧是同一个病：**单价，不是遍数**。
同一个 UB 预算、同一套 `DataCopy` 手法可以把 `x` 的一个窗口搬进 UB，
再用 `Gather`（A2 支持 `float/half/int32/bfloat16`，元素偏移寻址）把 `d2 <= r2` 一次算一段。
**这条才是 4/5 的主菜，但它要改扫描骨架（首 K 截断的顺序语义），风险比写侧高一个量级。**
建议顺序：`v325`（写侧，本报告）→ 读出写侧占比 → 若 4/5 仍在 0.1 s 级，再动读侧。

---

## 10. 验收清单（改完、发之前逐条打勾）

**代码**

- [ ] `RadiusTilingData` 只**追加**了 `lcSlots`，前面字段顺序未变
- [ ] `op_host`：`workspace_bytes` 仍为 0（`grep -n GetWorkspaceSizes`）
- [ ] `op_host`：`lcSlots` 在 `k%8 != 0` 时为 0（= 关闭批量写）
- [ ] `[CORE]` 段内**没有**任何 `DataCopy`/`TBuf`/`TPipe`/`LocalTensor` 字样
- [ ] 慢路（`else` 分支，含 `ph0/ph1`/`qa0/qa1`/接缝 `s1`）逐字节未动（`git diff` 看）
- [ ] 4 个上传文件都是 LF（`grep -c $'\r'` = 0）
- [ ] `radius.cpp` 字节数 < 390 KB（当前 37772 B）
- [ ] `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)` 仍在
- [ ] 无 `PRINTF` / `getenv`

**同步**

- [ ] `Flush()` 里 `SetFlag<HardEvent::S_MTE3>` + `WaitFlag` 一对，在两次 `DataCopy` **之前**
- [ ] `Flush()` 里 `SetFlag<HardEvent::MTE3_S>`，**不**在同一函数里 `WaitFlag`
- [ ] `BeginChunk()` 里 `if (pend_[cur_]) WaitFlag<MTE3_S>`
- [ ] `pend_` 初值全 false
- [ ] 若开预填：`PipeBarrier<PIPE_V>()` + `V_S` 一对

**不变量**

- [ ] `lc % 8 == 0`（host 侧算出来后打印/断言一次）
- [ ] 每次 `DataCopy` 的 `count` 形态恒为 8 的倍数（`idx_` 只在 `== lc_` 时归零、`lc_%8==0`、
      `base_` 从 `q0*K` 起、`K%8==0`）
- [ ] 4 张区总字节 ≤ 176 KB（`Lc=1024` ⇒ 32 KB）

**本地**

- [ ] `python -B tools/pre_submit.py ops/radius/v325-... --base ops/radius/v324-nospin --semantics probe` ⇒ **PASS**
      （S4/S6 应当**一字未变**；若变了，说明 `[CORE]` 被动了不该动的地方）
- [ ] `python -B scratch/mkcore.py && python -B scratch/run_bitsim.py` ⇒ `失败 0 次` + `被不变量拦下 OK`
- [ ] `.\partsim.exe` ⇒ exit 0
- [ ] `python -B tools/radius_hostsim.py --all` 仍 519/519（证不了 DMA，只证明契约没被碰坏）

**真机（就一发）**

- [ ] 8 格 `precision` 全 = 1
- [ ] 8 格时间全部回传（对比第 135 炮基线 `[55.7, 13.4, 4431.9, 133527.4, 106347.2, 3503.4, 86.0, 19.2]`）
- [ ] 没有 `Runtime Error` / `TLE`
- [ ] 按 §9.2 的决策表归档读数（**一条炮只回答一个问题**）

---

## 11. 附录

### 11.1 本报告引用的关键源码位置

| 内容 | 位置 |
|---|---|
| 两处标量 GM 写 | `ops/radius/v324-nospin/op_kernel/radius.cpp:188-193` |
| 空槽补齐循环 | 同上 `:329-331` |
| 快路归属（整查询） | 同上 `:543-559` |
| 慢路归属（64 B 行吸附 + 接缝） | 同上 `:560-644` |
| 尾部分派 4 个模板实例 | 同上 `:645-651` |
| 扫描的升序写序（四类分支） | 同上 `:206-332` |
| 已有的 DMA 先例（`S_MTE3`/`MTE3_S` 用法） | `ops/radius/v302-multibatch-dma/op_kernel/radius.cpp:316-360` |
| `DataCopy` 的 count/32 B 规则 | [`docs/research/vector_api.md`](../../../docs/research/vector_api.md) L99-106 |
| `DataCopyExtParams` 字段与对齐 | 同上 L122-134 |
| `GetValue/SetValue` 签名 + "不要大量使用" | 同上 L72-83 |
| UB = 192 KB / 可用 = UB−16 KB / GM 无对齐要求 | 同上 L288-301 |
| 硬约束速查表 | 同上 L305-318 |
| 语句形状（N≈8000、M≈75、K=32） | 同上 L323-332 |
| `TQue`/`TBuf`/`DataCopy` 规范写法 | `refs/ascendc-example-celu/submissions/sohnkee/op_kernel/celu.h` |
| 本仓的"抠 CORE 段编译"手法先例 | `build/research/specialize/scratch/{mkcore.py,harness.cpp}` |

### 11.2 `scratch/` 里的东西（都可以重跑，不影响提交面）

| 文件 | 作用 | 怎么跑 |
|---|---|---|
| `mkcore.py` | 从 v324 抠 `[CORE]`，生成 `core.inc` / `core_p.inc`（3 处写点打宏） | `python -B mkcore.py` |
| `partsim.cpp` | 输出归属模拟器：每槽被几个核写 / 每 64 B 行被几个核碰 / 每查询被几个核写 | `g++ -O2 -std=c++17 partsim.cpp -o partsim.exe; .\partsim.exe` |
| `partsim_out.txt` | 6400 个组合的明细 + 4 行汇总 | — |
| `bitsim.cpp` | 字节级等价模拟器（MODE 0/1/2/4 + 三条硬不变量） | `g++ -O2 -std=c++17 bitsim.cpp -o bitsim_p.exe`、`... -DPRISTINE -o bitsim_r.exe` |
| `run_bitsim.py` | 驱动 12 个 case × 4 个 cap × 2 个模式 = 108 次逐字节比对 + 违约检查 + burst 统计 | `python -B run_bitsim.py`（`--quick` 只跑 6 个 case） |
| `core.inc` / `core_p.inc` | 上面两个模拟器的输入（**别手改**，重跑 `mkcore.py`） | — |
| `bitsim_p.exe` / `bitsim_r.exe` / `partsim.exe` | 编译产物 | — |

### 11.3 与 v302 的关系（避免重复劳动）

`v302-multibatch-dma` 已经写过一遍 `RadiusDmaOutput`（`TBuf<VECOUT>` + `SetValue` + `DataCopyPad`），
**结构是对的，但它有三个不能照抄的地方**：

1. 它的 `DataCopyPad` 长度 `used_*8` 不保证 32 B 整数倍 ⇒ 按 §2.1 的规则会向下取整（若真跑起来）；
2. 它的 `Flush()` **发完就等**（`SetFlag<MTE3_S>` + 立刻 `WaitFlag`）⇒ 零重叠；
3. 它的路径在 8 个用例上一次都没执行（`seg==false`）⇒ **它不是"真机验证过"的先例，只是"编译过"的先例**。

本方案在这三点上都不同：长度恒 32 B 倍数、双缓冲延迟等待、门控挂在**8 格一定会走到的快路**上。
