# 21 · beizhi pinv impl1 三文件逐行（pinv_tiny / pinv_jacobi_impl1 / pinv_inverse199_impl1）

> 基目录：`官方参考/elec-ops-inspection/2026_elec_operator_competition/preliminary/submissioins/beizhi/code/pinv/op_kernel/`
> 共读 1283 行（444 + 412 + 427）。背景见 `09_pinv_四份对照.md`（beizhi 入口 linalg_pinv.cpp 341 行只是调度壳，实体在 22 个头里）。
>
> **先讲清"基本块级生成代码"这个结构**（三个文件共用同一套命名法，不看懂这个没法读）：
> - 方法名 `RunBlock29Block34Block43Block45` = 控制流图（CFG）节点编号的**拼接**：函数体就是 CFG 节点 29→34→43→45 四个基本块的代码原样落地。`RunBlock29` 是外层循环块，`RunBlock29Block37` 是 29 出口走 37 分支……链条越长，路径越深。
> - 每个方法开头的 `ExtractTypeNN_0 &x, ExtractTypeNN_1 &y, ...` 模板参数 = **该基本块的活变量集合**（NN = 节点号，_0.._k = 按序活变量）。生成器把每个块的 live-out 全部以引用传入，所以有的块带 10~12 个 ExtractType（tiny:41-48 十个；inverse199:41-47 十二个），看起来吓人，实际就是"这个块用到的所有变量"。
> - 后果：**注释几乎为零、魔数遍地**（这三个文件里带语义的注释只有 1 条，tiny:91 "Augmented Frobenius norm is a conservative inverse-norm bound."），但结构绝对规整——每块无副作用泄漏、无 goto、无跨块复用临时。这是"机器生成 + 人类调参"风格，与 snnu（人写+探针注释）、whu（DSL 组合）构成第三种形态。

---

## 一、实现方式

### 1.1 pinv_tiny.h（444 行）——小矩阵专用：整块驻留 UB 的 Gauss-Jordan

```
TinyPinv<T,N>            N 为编译期常量（≤50 级别），全 UB 单 slab
 ├─ Run (:117)            batch 跨核步进 GetBlockNum()
 │   └─ FastInverse (:61)
 │       ├─ 零填充 + 载入                 (:73-76)
 │       ├─ ‖A‖²_F（Mul 带步距版）        (:77-81)
 │       ├─ 增广单位阵 + offsets          (:84-87, 标量 SetValue)
 │       ├─ PinvTinyEliminate            (:89, 消元体在别文件)
 │       ├─ ‖A⁻¹‖²_F                     (:92-97)
 │       ├─ 验收: max(atol²,‖A‖²·rtol²)·‖A⁻¹‖² < 25   (:98-100)
 │       └─ PinvStoreTiny                (:101)
 │
 └─ UB 布局（手算字节偏移，无 InitBuffer 分区）:67-72
     mem[0..] 矩阵 | u=38408 | v=38928 | h=39448 | tmp=41496 | red=42528
     offsets=mem[45568](u32)  raw=mem[32768*4/sizeof(T)](T 视角)   :112-114
     总容量 48640 float = 194560 B ≈ 整个 UB

ColumnTinyPinv<T,N,G>    G 列分核并行的 Gauss-Jordan（主类，:128-427）
 ├─ constexpr ld = (N>16 && G>1) ? 136 : np + (N==50 ? 16 : 8)   :136-137  ← 按 N/G 硬编码行距
 ├─ Compute() (:267)
 │   ├─ ComputeBlock113 载入      (:247)  N==15 单行 Pad；否则 2D Pad（isPad=true 补零 :255）
 │   ├─ ComputeBlock114 offsets 倍增构造 (:258-265)
 │   ├─ ComputeBlock109 N==15 压缩打包   (:199-223)
 │   ├─ ‖A‖²_F                          (:288-292)
 │   ├─ ComputeBlock110 预缩放           (:225-245)
 │   ├─ 增广单位阵（每核只写自己 G 列）    (:298-300)
 │   ├─ minPivot2 = ‖A‖²·factor²·1e-10   :304
 │   ├─ ComputeBlock107 消元主循环        (:156-195)
 │   └─ 返回本核列块 ‖·‖²_F              (:307-312)
 ├─ PrepareOutput (:315)  Gather 拼装 + N%8≠0 时 GatherMask 压缩 (:332-337)
 ├─ WriteOutput  (:340)   DataCopyPad 连续写
 └─ Run (:390)
     ├─ G==1 → RunBlock111 (:372)  逐 batch：Compute→PrepareOutput→验收(:380-381)→WriteOutput
     └─ G>1  → 各核 base=GetBlockIdx()/G·n² (:397)
         Compute → 本核范数写 GM state（8B DataCopy :401-403）
         SyncAll (:405) → 读全组 G 个范数 (:406) → PrepareOutput (:407)
         验收 Σnorm: threshold·total < 25 (:409-421) → WriteOutput
```

**关键代码摘录**：

主元搜索——**64bit mask 直接喂 WholeReduceMax，主元下标走 indexBits 通道**（tiny:160-174）：

```cpp
uint64_t mask[2] = {active, 0};                       // :160 active=未消元行位图
WholeReduceMax(red, tmp, mask, 1, 1, 1, 8);           // :161 只在活跃行里取 max
LocalSync<HardEvent::V_S>();
float mx; float indexBits;
GetReduceMaxMinCount(mx, indexBits);                  // :165 下标打包在第二个返回值里
union IndexBits { float value; uint32_t bits; };
IndexBits chosen; chosen.value = indexBits;
uint32_t pi = chosen.bits;                            // :174 位重解释还原行号
```

消元本体——**一条 MulAddDst 完成整块 rank-1 更新**（tiny:181-193）：

```cpp
Gather(values, mat[(j + 1) * ld], offsets, pi * 4, remaining);   // :181 取主元下方整列
uint64_t pivotMask[2] = {1ULL << (pi % 8), 0};
Adds(column[pi / 8 * 8], column[pi / 8 * 8], -1.0f, pivotMask, 1, {1, 1, 8, 8});  // :183 主元位 -1（增广阵出单位阵）
active &= ~(1ULL << pi);                              // :185 位图摘除
Muls(piv, column, -inversePivot, np);                 // :188
if constexpr (N > 16 && G > 1)
    h = mem[39424 + ((j + 9) & 15) * 8];              // :190 16 槽轮转的 Brcb scratch
Brcb(h, values, (remaining + 7) / 8, {1, 8});         // :191 标量广播成行
MulAddDst(mat[(j + 1) * ld], piv, h, np, remaining, {1, 1, 0, ld / 8, 0, 1});  // :193 一次做完整个子阵更新
```

指数位预缩放（tiny:232-242）：

```cpp
ScaleBits scale;
int exponent = int((red...GetValue(0) >> 23) & 255) - 127;      // :238 从浮点位图抠指数
int halfExponent = exponent >= 0 ? (exponent + 1) / 2 : exponent / 2;
scale.bits = uint32_t(127 - halfExponent) << 23;                // :240 构造 2^(-exp/2)
factor = scale.value;
Muls(mat, mat, factor, np, n, ...);                              // :242 乘方级缩放（精确无舍入）
```

验收判据（tiny:98-99，与 :380-381、:418-419 三处同式）：

```cpp
float threshold = t.atol * t.atol > anorm * t.rtol * t.rtol ? t.atol * t.atol : anorm * t.rtol * t.rtol;
if (!(threshold * ix < 25.0f)) return false;   // :99 ‖A⁻¹‖²_F × max(atol,‖A‖·rtol)² < 25
```

### 1.2 pinv_jacobi_impl1.h（412 行）——Jacobi 一轮扫：多核列并行 + 纯向量补偿点积

```
PinvJacobi<T>（方法实现；类声明在 pinv_jacobi.h，本文件只给 impl1）
 ├─ Init (:376)   InitBuffer(buf, 194560)  ← 190KB 全量 UB :389
 │   固定槽位: u=0 v=512 a=1024 b=1536 tmp=2048 tmp2=2560 red=3072
 │   vj=3584 vk=4096 cj=4608 ck=5120 out=5632 raw=8192*4/sizeof(T)
 │   converted=12288 offsets=14336 bfOffsets=14848   :391-406
 │   工作区指针链: all(GM ws) → yall → ns → state  :385-388
 ├─ Pair(j,k) :95   ← 一次 Jacobi 旋转，全部成本在这里
 │   读两列 GM → 3 个 Dot(aa,bb,ab) :97-99
 │   退化跳过: aa/bb≤0 或 aa+bb<tiny :100-101
 │   收敛跳过: |ab| ≤ 2e-7·√(aa·bb) :102-103      ← 相对阈值
 │   稳定 tan: |tau|>1e8 ⇒ tt=0.5/tau；否则 sign/(|tau|+√(1+tau²)) :104-109
 │   旋转变换 u/v 列（Muls/Sub/Add + PIPE_V）:110-118
 │   重算范数 na/nb → 写回两列 :119-121
 │   同样的 c/s 施加到 V 行（vg）:122-134
 │   Store 新范数到 GM :135-136
 ├─ PreciseDot :183  ← fp32 指令堆出 fp64 级点积
 │   pad 到 2 的幂 :187-191；tmp=a·b :193
 │   Dekker split: Muls(ah,av,4097.0f) 拆 hi/lo :195-206
 │   low = ah·bh−tmp + ah·bl + al·bh + al·bl :207-221   ← 乘法误差精确回收
 │   PreciseDotBlock63: 向量 TwoSum 对半归约 :143-166
 │   PreciseDotBlock65: 标量尾 8 元 fast2sum :168-180
 ├─ Rebuild :259
 │   RebuildBlock62: Kahan 向量累加重建各列 :232-256
 │   tiny = 0.01·max(atol², mx·rtol²) :265-266
 │   循环赛配对: circle=(p+1)/2·2−1；j=(round+pair)%circle, k=(round+circle−pair)%circle :264-273
 │   part==0 核扫最大范数写 state :275-283
 ├─ OutputRow :287  y[row] = Σ_k (v_k[row]/norm_k)·u_k，norm=0 跳列 :293-298（Axpy）
 ├─ Refine :334
 │   残差 r = I − U·Vᵀ，逐元素 PreciseDot（p² 次全量补偿点积）:341-345
 │   RefineBlock61: Kahan 补偿修正量 :304-332
 │   输出转置: m≥n 直读；q>p 时 DataCopyPad 步距 {p,4,(qp−1)·4} + Gather 转置 :356-363
 │   bf16 输出: Cast(CAST_RINT) 后 2B 拷贝 :365-371
 └─ 标量 GM I/O: Store/Load 走 red 槽 {1,4,0,0,0} :55-68；Root 走单元素向量 Sqrt :36-43
```

**关键代码摘录**：

向量版 TwoSum 对半归约（jacobi:147-164，`h` 每轮减半）：

```cpp
for (uint32_t h = count / 2; h >= 8; h /= 2) {
    Add(sums, tmp, tmp[h], h);      // 配对相加
    Sub(zz, sums, tmp, h);          // fast b
    Sub(errors, tmp[h], zz, h);     // b − fast(b)
    Sub(zz, sums, zz, h);
    Sub(zz, tmp, zz, h);            // 误差回收（Knuth TwoSum 展开）
    Add(errors, errors, zz, h);
    Add(low, low, low[h], h);       // 低段误差归约
    Add(low, low, errors, h);
    Adds(tmp, sums, 0.0f, h);       // tmp ← sums
}
```

Dekker split 的乘法误差回收（jacobi:207-221，核心 5 步）：

```cpp
Mul(low, ah, bh, len);  Sub(low, low, tmp, len);   // hi·hi − fl(a·b) = 第一部分误差
Mul(pp, ah, bl, len);   Add(low, low, pp, len);    // hi·lo
Mul(pp, al, bh, len);   Add(low, low, pp, len);    // lo·hi
Mul(pp, al, bl, len);   Add(low, low, pp, len);    // lo·lo —— a·b 的精确余量全在 low
```

循环赛配对（jacobi:267-273，一轮内每列恰配一次）：

```cpp
for (uint32_t round = 0; round < circle; round++) {
    for (uint32_t pair = part; pair < pairs; pair += t.group) {
        uint32_t j = (round + pair) % circle,
                 k = pair == 0 ? circle : (round + circle - pair) % circle;
        if (j < t.p && k < t.p) Pair(j, k, tiny, true);
    }
    Sync();   // 每轮 SyncAll（group·groups>1 时）:23-29
}
```

### 1.3 pinv_inverse199_impl1.h（427 行）——199×199 专用：面板流水 + GM exchange 交换面板

```
PinvInverse199<T, N, FIXP>（N=199/256 等模板实例；FIXP 含义声明在策略头，本文件仅知
  FIXP&&N==199 走硬编码 200×200 输出路径 :292-310）

 ├─ Init (:126)  mat = LocalTensor(VECCALC,0,48640) :133（与 tiny 同一 190KB slab）
 ├─ InitBlock50 (:111)  N==199 面板宽自调:
 │     singleCols = ceil(pp/(group·8))·8, ≥16
 │     采纳条件 singleCols≤cols && singleCols·ld ≤ 19000  :117
 ├─ RunBlock29 消元主循环 (:264)
 │   for pc += panelCols:
 │     slot = ((pc/panelCols)&1)·panelCols·(pp+8)      :267  ← GM exchange 双缓冲奇偶槽
 │     ├─ RunBlock29Block37 (:250)  面板 owner 核:
 │     │    RunBlock29Block37Block41 (:214) 面板内逐列消元
 │     │      And(col_u16, idx_u16) 掩掉已消行 :219-220 → Pivot() :222
 │     │      Gather 下一列 + Brcb 到 (c0&7)·80 轮转槽 :226-229
 │     │      PreparePivot → Muls(piv,col,−inv) :235
 │     │      4 条 MulAddDst 象限更新 {1,1,0,26,0,10} :238-241
 │     │    DataCopy 把面板发布到 exchange[slot] :257
 │     ├─ Sync :270
 │     ├─ owner: RestoreOwnerRows + Update(m=1..cnt−1) :273-277
 │     │    Update (:19): Gather 一行 → 双 Brcb(low/high,{10,80}) :26-27
 │     │      → 4 象限 MulAddDst :29-32；c0==0&&c1≤56&&panelCols≤56 才走此快径，否则 UpdateGeneric :34
 │     ├─ RunBlock29Block34 (:189)  非 owner 核: DataCopy(exchange[slot]→panel) :194
 │     │    → RunBlock29Block34Block43 (:175) 逐列施加，Brcb scratch 按奇偶双缓冲 :181-182
 │     │      → ...Block45 (:140) 软流水:
 │     │        取下一面板主元行/perm/invs :145-150 → 先更新 q0/q1 象限 :152-155
 │     │        中间插 Gather 下一行 :154 → Brcb 下一对 low/high :157-158
 │     │        再更新 q2/q3 :159-160 ← 把 Gather 延迟藏在象限更新里
 │     └─ piv 复位成哑槽 mat[40000] :280（防悬垂引用）
 ├─ RefineInverse (:80)
 │     residual/corrected 在 GM state（pp² 双份），inv 在 iall :82-85
 │     chunk = min(64, 16384/wp) :97-99
 │     RefineInverseBlock31（仅 fp32&&N>0）: 每 8 行 BuildResidual→Gather→DataCopy :49-56
 │     → SharedInverseBlock6/5 → FinishRefinement :105-108
 ├─ RunBlock39 (:356)  逆矩阵按 perm 重排 + isq 度量
 │     ShiftLeft(idx, perm, 2) 字节化 :361 → 按 perm Gather 行 :367-368
 │     按 invs 列缩放（64 段循环 Mul）:370-374 → 散回 invall[perm·pp] :376-377
 │     rm·rmᵀ 外积 4 路累加 → Add 树归约 → Sum → isq :380-397
 ├─ RunBlock47 (:404)  敏感度判定:
 │     aa/ii/bb = red[8g..8g+2]
 │     if (!(ii · 1.4210854715202004e-14f < 6.4e-9f)) sensitive = true;   :411  ← 2⁻⁴⁶ 与 6.4e-9
 │     → AssessGroup(aa,ii,bb,...) :413
 ├─ RunBlock52 (:420)  needs>0 → CheckSpectralBound :425
 └─ RunBlock32 (:336)  输出:
       !failed && !outputReady 才做 :340
       fp32 → RunBlock32Block40（rowIndices 倍增构造 :297-301，每 8 行 Gather→DataCopyPad :303-310）
       bf16 → WriteBf16Inverse :346
       早退条件 batch≤groups && unbounded==0 && !sensitive :348-349
```

**关键代码摘录**：

软流水核（inverse199:144-161，节选）：

```cpp
if (j + 1 < stop) {
    auto nextPiv = this->panel[(j + 1 - pc) * (this->t.pp + 8)];     // :145 下一列已备好
    uint32_t nextRow = (uint32_t)(int32_t)nextPiv.GetValue(this->t.pp);
    this->perm.SetValue(j + 1, nextRow);  this->invs.SetValue(j + 1, nextPiv.GetValue(this->t.pp + 1));
    if (this->first > pc) this->idx.SetValue(nextRow, uint32_t(0));  // :150 已消行位图清零
    uint32_t q0 = nextRow & 192, ...;                                // :151 象限基址
    MulAddDst(this->mat[q0], this->piv[q0], (q0 & 64) ? hCur : lCur, ..., {1, 1, 0, 26, 0, 10});
    PipeBarrier<PIPE_V>();
    Gather(this->tmp, this->mat, this->ofs, nextRow * 4, ac);        // :154 Gather 藏在两次更新之间
    MulAddDst(this->mat[q1], ...);  PipeBarrier<PIPE_V>();
    Brcb(lNxt, this->tmp, (ac + 7) / 8, {10, 80});                   // :157 为下一轮备好广播
    Brcb(hNxt, this->tmp, (ac + 7) / 8, {10, 80});
    MulAddDst(this->mat[q2], ...);  MulAddDst(this->mat[q3], ...);   // :159-160
}
```

敏感度魔数（inverse199:410-413）：

```cpp
float aa = this->red.GetValue(idx8), ii = this->red.GetValue(idx8 + 1), bb = this->red.GetValue(idx8 + 2);
if (!(ii * 1.4210854715202004e-14f < 6.4e-9f))     // :411 1.42e-14 = 2^-46
    sensitive = true;
this->AssessGroup(aa, ii, bb, g, needs, unbounded, accept, myOk);
```

面板宽自调（inverse199:113-121）：

```cpp
uint32_t singleCols = (this->t.pp + this->t.group * 8 - 1) / (this->t.group * 8) * 8;
if (singleCols < 16) singleCols = 16;
if (singleCols <= this->t.cols && singleCols * this->ld <= 19000) {   // :117 UB 预算闸门
    this->panelCols = singleCols;  this->cols = singleCols;
    this->first = this->part * this->cols;
}
```

---

## 二、好在哪里

1. **主元搜索零压缩**（tiny:160-161, 185）：64bit 位图 `active` 直接当 `WholeReduceMax` 的 mask，消元一行就 `active &= ~(1ULL<<pi)`，下一轮 reduce 自动跳过已消行。不需要 compact、不需要索引数组、不需要分支。配合 indexBits 通道回传主元下标（tiny:165-174），一次 reduce 拿"值+下标"两样。
2. **一条 MulAddDst 消一列**（tiny:193；inverse199:29-32, 238-241, 152-166）：`repeat=remaining 行 × np 列` 的整块 rank-1 更新压进单条指令；拆 4 次是为了绕开 64 列×步距的寻址上限（64/64/64/8 四象限）。我方 v124 的逐行消元在这里是 1 条指令对 n 条指令的差距。
3. **fp32 指令堆出 fp64 精度点积**（jacobi:183-228）：Dekker split（4097=2¹²+1 拆 hi/lo，:195-206）+ 乘法余量 4 项回收（:207-221）+ 向量 TwoSum 对半归约（:143-166）+ 标量尾 8 元 fast2sum（:168-180）。全程无 fp64 硬件依赖。Jacobi 对角化对 ab 点积精度极敏感，这是它能收敛到 2e-7 相对阈值（:102）的底气。
4. **Brcb scratch 槽位轮转代替加屏障**（tiny:190 `mem[39424+((j+9)&15)*8]`；inverse199:224 `(c0&7)*80`；:181-182 奇偶双缓冲）：循环内 Brcb→MulAddDst 存在跨迭代 WAW，用多槽轮转让上一轮 scratch 不被覆写，代价只是 UB 空间。
5. **软流水把 Gather 延迟藏进象限更新**（inverse199:152-160）：Gather 下一主元行插在 q0/q1 更新与 q2/q3 更新之间，延迟被两条 MulAddDst 消化。
6. **GM exchange 双缓冲面板**（inverse199:267, 194, 257）：owner 核算完面板经 `exchange[slot]` 发布，slot 按面板序号奇偶取槽——owner 写下一面板与非 owner 读上一面板互不干扰，Sync 次数从"每列一次"降到"每面板一次"（:270）。
7. **验收判据与 tiling 联动**（tiny:98-99/380/418）：`max(atol²,‖A‖²·rtol²)·‖A⁻¹‖² < 25` 三处同式；G>1 路径把 G 个列块范数加总后统一判（:409-421），多核结果与单核语义一致。列块范数在 Compute 里顺带算好（:307-312），零额外开销。与 09 号文档第 4 节"容差语义进 tiling"互为印证。
8. **指数位预缩放防上下溢**（tiny:232-242）：从 anorm 浮点位图抠指数、折半、按位重组出 2^(−exp/2)，乘上去**精确无舍入**。消元在 [~1,2] 量级做，天然免疫 fp32 动态范围。N≤16 直接用界限拦截（:228-230，2⁻²⁴ 与 2²⁴ = fp32 尾数精确表示边界）。
9. **UB 里完成输出转置与压缩**（tiny:315-337；jacobi:356-363）：permutation 字节偏移 + Gather 拼行；N%8≠0 用预置 pattern 位图 + GatherMask 压缩（tiny:283-286, 332-337）；q>p 的转置用步距 DataCopyPad + Gather 两次搬运完成（jacobi:358-362）。输出路径零 GM 往返重排。
10. **`noinline, aligned(128)` 函数包装**（tiny:429-436）：`AlignedTinyInverse` 把小矩阵快路径变成 128 字节对齐的 noinline 入口——冷热隔离，热路径入口 icache 友好。
11. **Jacobi 收敛阈值全是相对量**（jacobi:102 `2e-7·√(aa·bb)`；:266 `tiny=0.01·max(atol²,mx·rtol²)`）：矩阵整体缩放不影响轮数与判定，容差语义从 tiling 一路传到旋转跳过条件。

---

## 三、不容易想到的

1. **把下标塞进浮点 reduce 的返回值**（tiny:165-174）：`GetReduceMaxMinCount(mx, indexBits)` 第二返回值是 float，用 union 位重解释成 uint32 下标。多数人不知道（或不敢用）reduce 硬件会捎带下标——省掉"先求 max 再全文比对找下标"的整轮扫描。
2. **And 掩码消元列**（inverse199:219-220）：`And(col_u16, idx_u16)` 用位图把已消行元素直接清成 +0.0，让 Pivot() 的 max 天然选不到它们。比 compact 再 reduce、reduce 后比对下标都便宜。不变量靠 :201-202/150 的 `idx.SetValue(row, 0)` 维护。
3. **offsets 表的倍增构造**（tiny:205-212, 258-265；inverse199:297-301）：`offsets[step] = offsets + step·ld·4, step=8,16,32...` 用 log₂ 轮 Adds 构造整张步距表——"构造下标数组"本身也向量化了。
4. **单元素 sqrt 借向量管道**（jacobi:36-43）：标量域没有 Sqrt，就 `S_V → Sqrt(red,red,1) → V_S` 算一个数；配套标量 GM 读写全走 red 槽 + DataCopyPad {1,4,0,0,0}（:55-68）。
5. **Jacobi tan 公式带溢出闸**（jacobi:104-109）：`|tau|>1e8 时 tt=0.5/tau`——直接算 `1/(tau+√(1+tau²))` 在 tau 大时 tau² 溢出，分岔点 1e8 保证 `1+tau²` 恒在 fp32 安全区。
6. **`circle=(p+1)/2·2−1` 的奇数轮次**（jacobi:264）：p 为偶数时取 p−1 轮（奇数），配对公式 :269 用"虚拟第 p 列"凑奇数圈——循环赛定理（p 偶需 p−1 轮）的直接实现，一轮内每列恰配一次、不重不漏。
7. **验收判据放矩阵范数域**（tiny:98-99）：‖A⁻¹‖ 与容差乘积 < 5 的平方形式。把"病态到什么程度就放弃"翻译成 Frobenius 域一个标量不等式，比逐元素秩判定便宜得多，且列分核后可加总（:409-421）。
8. **UB 预算闸门选面板宽**（inverse199:117 `singleCols·ld ≤ 19000`）：面板宽按 `核数→每核列数→UB 占用` 算上限，超了回落，不是拍脑袋的 16/32。与 09 号文档 §1①"面板加宽被 UB scratch 挤爆（758→5593μs）"是同一约束的显式表达——它在源头就绕开了这个坑。
9. **哑槽复位防悬垂**（inverse199:280 `this->piv = this->mat[40000]`）：面板循环结束把成员指针指到安全零块（:378 还 Duplicate 清零），防后续块误用失效 panel 指针。
10. **`volatile float` 保住 fast2sum**（jacobi:174-179）：volatile 禁止编译器把 `ns−sum` 折叠回 `a`（浮点非结合性会被"优化"掉）。不写 volatile，整个补偿归约在部分编译器上被消掉，且报错不显性。

---

## 四、容易想错的

1. **把 25.0f 当拍脑袋魔数**（tiny:99, 381, 419）：它是 `max(atol,‖A‖·rtol)·‖A⁻¹‖ < 5` 的平方形式，5 是经验裕度。想错方向的人会把它当独立阈值到处抄——它成立的前提是 anorm 是**平方和**（‖·‖²_F，tiny:288-292 由平方和归约而来），换实现时量纲要重推。
2. **以为 G>1 时每核各自判验收**（tiny:409-421）：不是。每核只出列块范数，`total` 加总后统一判（‖A⁻¹‖²_F 跨列块可加，单列块范数不构成判据）。想成"各核各判"会导致边界列误杀/误留。
3. **以为 tiny 路径的标量 SetValue 循环是性能隐患**（tiny:84-87, 277-282, 407-410）：N≤50、G≤8 的量级下总共几十次标量写，成本可忽略；真正的成本在消元的向量段。想错的人会花一天把这些循环向量化，收益≈0。（jacobi:407-410 的 offsets 表同样如此。）
4. **以为 Brcb 的 {10,80} 是笔误**（inverse199:26-27）：repeat-stride 10 = 80 float = Brcb 每个标量广播出 8 float 一组，配合 MulAddDst 的 dst-stride 26（ld=208/8）构成"行距 208 的 4 象限写"。想错的人改掉这两个数，数据立刻错位且不报错。同理 tiny:193 的 {1,1,0,ld/8,0,1} 最后一位 repeat-stride=1 是"行到行连续"。
5. **以为 jacobi 多核版每轮只需一次同步**（jacobi:273 + :23-29）：是每**轮**一次 SyncAll，但 Pair 内部还有 4 次 GM 列读写 + 2 次范数 Store + 2 次 Load（:97-136），全部带 PIPE_ALL Fence（:84-93, 118, 132）。一个 Pair ≈ 8 次 PIPE_ALL——按 09 号文档 §1⑤ 的 0.11μs/drain，单 Pair 屏障当量 ≈0.9μs；p=200 一轮 100 对 × p−1 轮，屏障成本是百μs 级。这个设计的性能账本其实不便宜，赢在精度与正确性。
6. **以为 FIXP 是"定点数"**（inverse199:292-310）：本文件只能看出 FIXP&&N==199 走硬编码 199/200 常量的专用输出路径（DataCopy 40000 = 200×200）。FIXP 的真实语义在策略类头文件，别按字面猜。
7. **以为 Refine 的 p² 次 PreciseDot 是浪费**（jacobi:341-345）：残差 r = I − U·Vᵀ 逐元素用补偿点积，成本 p²·(约 40 条向量指令)。但残差精度直接决定 refine 是否收敛——这里省精度等于把 refine 白做。昂贵≠错。
8. **以为 `aa+bb<tiny` 的退化判据可以省**（jacobi:100-101）：没有它，两列全零/近零时 tau=0/0 得 NaN，c/s 变 NaN 污染整列。数值算法的退化分支不是防御式编程冗余，是必要路径。
9. **以为 isq 是 ‖A⁻¹‖**（inverse199:380-397）：isq 由 rm 行外积累加再 Sum 得到，是 rm（按 perm 重排后的逆行块）的 **‖·‖² 域**量，供 :411 的敏感度判据用；它不是最终验收值，最终验收在 AssessGroup/CheckSpectralBound（:413, :425，声明在别处）。隔着文件猜语义最容易错。
10. **反过来看，容易想"对"但这里没做的事**：没有用 `false &&` 死路径（我方 v124 有 46 处）；没有把 GM 当内存反复往返（每列只在 Pair 进出时读写一次）；屏障虽多但全部收在 `Fence()/Sync()` 两个封装里（tiny:26-29, jacobi:18-29），没有散装裸调用——想抄它的人第一步应该抄封装，而不是抄屏障。

---

## 五、与我方对照

我方 = snnu 致远队 v124（本地）/ v189（公开仓，见 09 号文档 §0）。

| 维度 | beizhi（本三文件） | 我方 v124 | 我方 v189 已改 |
|---|---|---|---|
| 消元粒度 | 一条 MulAddDst 整块 rank-1（tiny:193） | 逐行逐元素 | 已改成分块（09 §5） |
| 主元搜索 | 64bit mask reduce + indexBits 下标（tiny:160-174） | 逐元素 GetValue | — |
| 小矩阵 | 全 UB 驻留，一次算完（tiny:61-103） | GM 当内存，n 读 n 写 | — |
| 点积精度 | fp32 指令堆 fp64 级（jacobi:183-228） | 直接 fp32 累加 | v189 注释未见同类补偿 |
| 屏障风格 | PIPE_ALL 全封装在 Fence/Sync（jacobi:18-29），Pair 内 ~8 次/旋转 | 散装 PIPE_ALL 密度 61.2‰ | 0.11μs/drain 已量化（09 §1⑤） |
| 注释/可维护性 | 魔数遍地、几乎零注释（仅 tiny:91 一条） | 重探针注释（v189 每条实测带行号） | — |
| 验收语义 | max(atol,‖A‖·rtol)·‖A⁻‖<5 平方形式，tiling 传入（tiny:98） | kernel 内判定 | — |

**三条可立即吸收**：

1. **补偿点积**（jacobi:183-228）可以直接搬进我方 refine/残差计算——v189 的 refine 已确认是 M 饥饿型 GEMM（09 §1③），但精度侧未见补偿累加。若我方某个测试点卡在 1e-3 精度线，这是第一嫌疑补丁。
2. **面板宽的 UB 预算闸门**（inverse199:117）：我方 v189 的 CI_NB=16 结论（09 §1①）是实测反推的；beizhi 把同一约束写成 `singleCols·ld ≤ 19000` 的编译期/运行期闸门。若线上 shape 变化（T7/T8 教训，R2 已收），闸门式自适应比固定 16 更稳。
3. **64bit mask 主元搜索 + indexBits 下标**（tiny:160-174）：zju 用 WholeReduceMax+mask+GetReduceMaxMinSpr（09 §3），beizhi 用同族但把"活跃行位图"做成一等的循环状态（tiny:185）。我方逐元素 GetValue 的主元搜索两个版本都该淘汰。

**三条反面（不要照抄）**：

1. **屏障账本**：jacobi 的 Pair 每次旋转约 8 次 PIPE_ALL（:84-93, 118, 132），RebuildBlock62 每列 10 次 PIPE_V（:242-251）。按 0.11μs/drain，p=200 时一轮扫的屏障当量在百 μs 级——它用精度换时间。我方若搬它的 Jacobi 结构，必须先把 Fence 换成窄化屏障（R2 已证 `PIPE_MTE3` 窄化安全）。
2. **魔数零注释**（tiny:99 的 25.0、inverse199:411 的 2⁻⁴⁶/6.4e-9、jacobi:195 的 4097）：三个文件合计 1 条注释。我方 v189 的探针注释风格（每条实测带条件与探针名）在可维护性上完胜，抄算法时必须补回推导注释，否则下一个人改 1e-10（tiny:304）时不知道它是 minPivot 的相对秩阈值。
3. **G>1 路径的 PrepareOutput 在验收前执行**（tiny:407 在 :418 判定之前）：失败路径白做一次 Gather 拼装。量级不大（一次 ac·np 的 Gather），但说明生成代码的块顺序不等于最优顺序——别把"大厂顺序"当"最优顺序"。

---

## 附：核对记录

写完后 grep 复核：tiny:99/160-161/174/183/190/193/232-242/304/380/407/418/429-436 ✓；jacobi:102/104-109/147-164/174-179/195/207-221/264-273/341-345/389 ✓；inverse199:117/152-160/181-182/219-220/224/267/280/348/411 ✓。注释实测数字：本三文件注释中无 μs/% 实测数据（唯一语义注释 tiny:91 已抄录）；所有数字均来自代码字面量，已逐个标行号。
