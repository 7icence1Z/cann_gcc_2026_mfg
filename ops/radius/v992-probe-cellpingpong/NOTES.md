# v992-probe-cellpingpong —— 建候选相位「装载乒乓」重写（DD=2 非 fp16）

- **血统**：整目录复制 `ops/radius/v940-c2vec`（`op_kernel/radius.cpp`
  md5 `3FDCDA816CE866E4E122719D2524F237`，134 063 B）。
  本包 `op_kernel/radius.cpp` = **136 876 B（+2 813 B）**，md5 `E59FAB957335F123A3F9707B18112D53`。
- **sid**：未发。
- **为什么不是已封方向**：§0.5 封的是「写端 / 造表 / 屏障 / blockDim / NB 一刀切」；
  本条改的是**装载与算术的重叠**，v940 里 `RadiusCellLoad` 的
  `SetFlag<HardEvent::MTE2_V>(0); WaitFlag<HardEvent::MTE2_V>(0)`（L1474）是**紧贴、零重叠**的。
  `build/probe-residual/REPORT.md` §13 已把这一段的边际价格单独量出来（v990/v991 两发放大器）。

## 唯一性能变量（一条）：装载乒乓

`RadiusCellGroup` 的 slab 循环里，`RadiusCellLoad` 不再是「DMA → 立即等 → Gather」，而是：

1. **进入循环前**先为 slab 0 发射 DMA（`RadiusCellIssue`，只 `DataCopy` + `SetFlag`，**不等待**），事件号 0；
2. 第 i 轮：`WaitFlag<MTE2_V>(i&1)` 等到 slab i 的数据 ⇒ **立刻发射 slab i+1 的 DMA**（另一格，事件号 `1-(i&1)`）
   ⇒ 再 `Gather` 两次解交错 ⇒ 之后是**原封不动**的桶 / `CompareScalar` / `GatherMask` / `flush`。
3. 于是 slab i+1 的 GM→UB 传输**整个躲在 slab i 的 17 条块操作后面**（≈12 µs 的计算量对 ≈1.4 µs 的传输）。

槽位与事件号严格交替（`buf = (st/slab)&1`），每次 `SetFlag` 恰有一次 `WaitFlag` 配对；
循环出口（最后一轮不再发射）`pend == -1`；`RadiusCellExact` 返回 false 走 `break` 之前**显式排空**在飞的装载
（否则陈旧 flag 会污染下一个 cell 的 `MTE2_V(0)` 配对）。

## 配套两项（不可拆，逐条说明）

**(a) 删 `u.term`，桶内 d≥1 的临时改指 `u.work`。**
`term` 只是 `(x-clamp)^2` 的中间结果：原式 `Sub(work,plane,v); Mul(term,work,work); Add(dist,dist,term)`
改成 `Sub(work,plane,v); Mul(work,work,work); Add(dist,dist,work)`（`Sub` 变成 `dst==src1` 的原地运算，
AICore 逐 lane 读后写，合法；本仓已有 `Mins(v,v,…)`/`Mul(v,v,v,…)` 同型先例）。
**op 数与舍入序完全不变、结果逐位相同**，但省掉一个 16 KiB 缓冲。
不拆的理由：`term` 占的 `[120K,136K)` 正是第二格 raw 槽的位置。

**(b) `dist` 基址可重定位到 `[72K,88K)`（`packed(2)` 死窗），只在 `DD==2 && !FP16` 时生效。**
`packed(d)` 只在 `for d<DD` 里被用（另有固定的 `packed(3)` 做见缝插针下标）⇒ **DD≤2 时 `packed(2)` 是死区**。
`dist` 躲进死区后，`[104K,136K)` 变成两格各 16 KiB 的 raw 槽（`raw`@104K、`raw2`@120K），
**UB 末端一字节不增**（`static_assert(170*1024+6144+512*4 <= 192512)` 原样通过）。
不拆的理由：没有这两格就没有乒乓。

## 作用域（为什么只有 c4 该动）

| 实参 | pp 是否生效 | 说明 |
|---|---|---|
| `DD=2, FP16=false` | **是** | c4 / c6 的 cells 臂 |
| `DD=2, FP16=true` | 否 | `halves`@128K 与第二格 `[120K,136K)` 重叠 ⇒ 保持原同步装载 |
| `DD=3` | 否 | 一格 DD=3 块要 24 KiB ⇒ 两格 48 KiB 放不下 ⇒ 保持原同步装载 |

⇒ c1/c2/c7/c8（grid / seg / 逐查询臂）与本包**逐字节无关**的代码路径；
c3/c5 的 cells 臂只受 (a) 的等价改写影响（同 op 数）。

## 预登记判据（先写死，再看读数）

- 基准：c4 = **584.988 µs**（v940-c2vec 判题读数，同一 `tbest` 快照）。
- **c4 ≤ 520 µs（−11% 以上）** ⇒ 乒乓全额兑现，装载延迟是真钱 ⇒ 继续沿「深流水 / 更大 slab」加码。
- **520 < c4 ≤ 565 µs（−3.4% ~ −11%）** ⇒ 部分兑现 ⇒ 按 §13 的斜率表反推真实 DMA 暴露价，再决定是否加深。
- **c4 ≥ 578 µs（−1.2% 以内）** ⇒ 装载延迟不可遮或已被别的项吃掉 ⇒ **本机制关闭**，
  c4 的钱只剩「减少块操作条数（= 加大 slab 宽度）」，而那要 UB 容量（当前 192 KiB 已满）。
- 其余七格预期：走不到本包新代码的格**逐位同 v940**；源码 +2 813 B 的体积税按历史同量级估
  µs 四格 +1% ~ +4%（净代码约 +1.6 KB，注释占约 1.2 KB）。
- **发射顺序**：先发 `v990-probe-cellload2x`。若 `Δµs ≥ 60 µs`（即装载边际价 ≥ 1.0 µs/块操作）才发本包；
  若 `Δµs ≤ 21 µs`（装载价 ≈ 向量 roofline）则本包**不发**。

## 门禁读数（本机，只证语义）

`_suite_vec` **29/29 PASS**、`_suite_cells` **8/8 PASS**、`_suite_seg` **13/13 PASS**、
`_golden_cmp`（对 v940）**8/8 逐字节相同**、`_prefire_check` **PASS 可发（0 err / 0 warn，差分 68 行）**、
`lint_aicore_cast` **0 处可疑**。生成脚本 `build/probe-residual/mk992.py`（索引无关的字符串手术，全程 assert）。
⚠️ 本地 shim 不实现 UB 地址别名语义 ⇒ **别名校验本机做不了**，只能靠上面这份手推的地址账（(a)(b) 两节）。
