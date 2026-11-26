# v990-probe-cellload2x

**仪器探针（幂等放大器）**：要的是 c4 的 Δµs，用来切开建候选相位 355.8 µs 里的「装载等待」。
两侧判定互斥，见下。**不是提速包，不与纪录比分数。**

## 唯一变量

`op_kernel/radius.cpp` L1637（`RadiusCellGroup` 的 slab 循环内，唯一一处 Group 侧装载）：

```
-        RadiusCellLoad<DD,FP16>(u,a.x,st,len);
+        for (int rep=0; rep<2; ++rep) { RadiusCellLoad<DD,FP16>(u,a.x,st,len); }
```

**幂等性与安全性**：`RadiusCellLoad` 把**同一段 GM**（`a.x + st*DD`）装进**同一块 UB**
（`u.raw` → `u.plane(d)`），且**以 `PipeBarrier<PIPE_ALL>`（L1477）收尾** ⇒ 第二遍的 `DataCopy`（MTE2）
不可能抢在第一遍的 `Gather`（V）前面 ⇒ 两遍结束后 UB 内容逐位等于一遍，输出**逐字节不变**。
放大段每次 = 1 `DataCopy`（D=2 时 16 KB）+ 2 `Gather`（2048 lane）+ 1 `PipeBarrier<PIPE_ALL>`
+ 1 对 `SetFlag/WaitFlag<MTE2_V>`。

## 这不是已闭方向

- 已闭的「流水/屏障」是 `PipeBarrier<PIPE_ALL>`→flags 0.08、依赖深度 0.00、flush 合并 0.010，
  **全在 µs 四格（c1/c7/c8）量的**；而那四格的算术量已被 `v637-gmfloor` 证明 ≈0（6.290 vs 6.687）
  ⇒ **它们从来没有量过建候选相位的装载等待**。
- `v659/v663`（NB 2048→4096，c5 −11.7%）证的是「每块访问 ≈1317 cycle」，且那两发在 **grid 臂**上，
  与 cells 臂的 `slab` 无关 ⇒ 也不能替代这一发。

## 预登记判据

c4 基线 **584.988 µs**（v940 同窗）。放大段 = 20 个 Group slab-iteration × 3 op（n=20000 ⇒ ⌈n/2048⌉=10，
2 格/核）；**这一发与 m 无关**（Group 只依赖 n）。
斜率换算：`P_L = Δµs × 1.8e9 / 60`（cycle 每装载 op，含 DMA 与 flag）。

| Δc4 | P_L（cycle/装载op） | 判定 |
|---|---|---|
| **≥ +14%**（≥ 82 µs） | ≥ 2460 | **H1 成立**：装载/等待是相位第一大项 ⇒ 预取、双缓冲、合并装载都有量级 |
| **+7% ~ +11%**（41~64 µs） | 1230~1920 | 装载与算术**同价** ⇒ H2 形态（每个 op 都是 ~1300~1650），预取最多挣一次 op 的钱 |
| **≤ +4%**（≤ 23 µs） | ≤ 690 | **H1 死**：装载便宜（不到一次算术 op 的价格）⇒ 钱不在装载 |
| −2% ~ +2% | ~0 | 装载**已被完全隐藏**——与 L1474 的同步 `WaitFlag` 矛盾 ⇒ 先怀疑窗口，不要当机制 |

其余七格：**c1/c2/c7/c8 应 ±2% 不动**（不进 cells 臂）；c5 若同臂会**同向放大**（slab 数随 n 更大，
20→32 个 iteration/核），c3/c6 视 `armWorth` —— 它们**只做旁证，不做判据**。

## 落盘指纹

- 血统：`v940-c2vec`，内核 md5 `3FDCDA816CE866E4E122719D2524F237`，134 063 B
- 本包内核 md5 `C6844C3602A46453A4E51B1B97436ECB`，**134 203 B（+140 B）**
- 生成：`build/probe-residual/mk990_991.py`（逐行索引打补丁，锚点带 assert）
- **未发**（本包没有 sid；不要借用别人的 sid）
- 体积注记：旧参照上限 134 104 B（v848 的尺寸）本包超 99 B；真正的编译悬崖 ≈390 KB ⇒ 余量 256 KB。
  探针不参与体积税结论。
- 门禁：`_suite_vec` 29/29、`_suite_cells` 8/8、`_suite_seg` 13/13、`golden_cmp` 8/8 逐字节相同、
  `_prefire_check` 0 err / 0 warn、`lint_aicore_cast` 0 处 —— **只证语义，不证性能。**

## 与谁配对

与 `v991-probe-cellbar2x` 配对 ≡ 两段斜率联立（见 `build/probe-residual/REPORT.md` §13）：
`P_L = Δ990/60`、`P_C = Δ991/220`，自检 `78·P_L + 310·P_C ≟ 640 440 cycle`（m=6000 场景）。
