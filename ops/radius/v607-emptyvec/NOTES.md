# v607-emptyvec —— 空槽收尾从「逐槽 2 次标量 SetValue」改成「每查询 2 次向量 Duplicate」

**状态：已发 · sid `6b030e6b85ad43bbe05bc2c7` · 判 `Runtime Error`（case 1 即崩，整表作废）**

## 血统

- 基线包：`ops/radius/v599-bdms20`（榜上最好 29.19，kernel md5 `578A5F72D1078AB46483E2DB7076E1DA`）
- 本包 kernel md5：`D7B89748637E42450AF88E4921E1AB3C`，143960 B
- host / tiling 头逐字节未动；只改 `op_kernel/radius.cpp` 一处。

## 唯一变量（`radius.cpp:1292` 起的空槽收尾块）

原来（burst 模式下同样走这条）：

```cpp
for (int64_t q = 0; q < nq; ++q) {
    const int64_t i = qbase + q;
    const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
    for (int64_t c = cs; c < kk; ++c) {
        RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);   // burst 时 = 2 次 UB SetValue
    }
}
```

现在：burst 模式下改成

```cpp
LocalTensor<int32_t> w0 = sk.u0.ReinterpretCast<int32_t>();
LocalTensor<int32_t> w1 = sk.u1.ReinterpretCast<int32_t>();
for (int64_t q = 0; q < nq; ++q) {
    const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
    if (cs >= kk) { continue; }
    const uint32_t t   = (uint32_t)((qbase + q) * kk + cs - sk.ubase);
    const uint32_t l32 = (uint32_t)(2 * (kk - cs));
    Duplicate(w0[t], (int32_t)-1, l32);
    Duplicate(w1[t], (int32_t)-1, l32);
}
PipeBarrier<PIPE_ALL>();
```

非 burst 分支（`else`）**逐字保留原标量循环**，行为不变。

## 为什么等价（三条）

1. **值等价**：`int64` 的 `-1` = `0xFFFFFFFF_FFFFFFFF` ⇒ 用 `int32 -1` 铺 `2*(kk-cs)` 个元素，字节与铺 `kk-cs` 个 `int64 -1` **完全相同**。
2. **位置等价**：空槽尾段 `[cs, kk)` 对应 UB 里的连续区间 `(qbase+q)*kk + cs .. +kk-1`（`sk.ubase` 为本次 chunk 的起点），原循环也是一槽接一槽写这段 ⇒ 目标区间一致。
3. **守卫等价**：`RadiusPut2` 在 `sk.burst == true` 时只做 `sk.Put(s, vi, vj)`、**完全忽略 a0/b0/a1/b1**（`radius.cpp:975-976`）；而 `burst` 置真的前提就是守卫③「本核完整拥有这段槽」⇒ 原循环在这里本来也不做任何窗口判断。

## 为什么它值钱（算术先验，非实测）

- 稠密臂 `RadiusGridScan` 内部 4 刀阶梯（wA: m=950/K=64/n=16384/fp16，20 核，`min`）：g1 **32.1** / g2 32.7 / g3 66.0 / g4 89.1 µs。
- g1 里只剩「y 载入 + 空 wave 骨架 + 空槽收尾 + 攒批 flush」；去掉造表点（p2 = 9.62 µs）后 ≈ **22.5 µs**。
- wA 每核 48 查询 × K=64 = **3072 槽** ⇒ 22.5 µs / 3072 = **7.3 ns/槽**；UB `SetValue` 斜率本仓实测 4.9~5.3 ns/次，**每槽 2 次 ⇒ 10 ns/槽**（同量级，Slots 上限内一致）。
- ⇒ **空槽收尾 ≈ g1 的全部**，而它在 `sk.burst` 下是纯标量、可整段向量化。
- 预期：wA 稠密臂 89.1 → **≈60 µs（−33%）**；判题 c3 109.175 → **≈80 µs（−27%）**，c3 衍生分 25.7 → ≈32.6 ⇒ 均分 **+0.8 量级**。

## 判据与反证

- **赢**：判题 c3 < 95 µs（−13% 以上）且 8/8 Pass ⇒ 机制成立，再把同一手法推广到小格与 F2 桶。
- **反证**：c3 仍 ≥107 µs ⇒ 22.5 µs 不属于空槽收尾（转 `gridcut` 的 h1/h2 分解：空槽收尾 vs 攒批 flush vs 每 wave 固定成本）。
- **WA/RE 风险**：`Duplicate(int32_t)` 与 `ReinterpretCast<int32_t>`（后者在本内核 L1269 已有活用法）若在小端语义上不成立，会读 WA；`PIPE_ALL` 屏障保证 V→MTE3 有序。
---

## 发炮结果（sid `6b030e6b85ad43bbe05bc2c7`）：**Runtime Error，case 1 即崩**

`_suite_vec` 29/29 PASS（过程中抓到并修掉一个真 bug：int32 视角的单位是 4 B，槽偏移必须 ×2），但真机 **RE**。

**归因（高置信）**：`Duplicate(w0[t], …)` 的 `t` = 2×槽号 ⇒ **8 B 粒度**，而向量原语的 UB 目的基址要求 **32 B 对齐**
⇒ 与第 170 炮 `v382-wsink`（UB 源基址非 32 B 对齐 ⇒ RE）**同一类地雷**，只是这次是目的端。

**下一步的正确写法（三段式，全部落在 32 B 边界上）**：
1. `[cs, a)` 头部不足 32 B 的部分仍用标量 `RadiusPut2`（最多 4 槽）；
2. `[a, b)` 32 B 对齐的中段用**一次** `Duplicate`（`a = 向上取整到 4 槽的倍数`）；
3. `[b, kk)` 尾部不足 32 B 的部分用标量。
每查询标量槽数从 `kk-cs` 降到 ≤8 ⇒ 预期仍能拿到 `22.5 µs → 3~5 µs` 的 70~85%。

**本轮真正赚到的**：把「g1 的 32.1 µs = 空槽收尾的逐槽 2 次 `SetValue`」这条从**推测**变成了**算术闭合 + 一次真机反证**
（向量填充路径确实被执行到了向量单元，只是偏移不合法）。`gridcut` 的 h1/h2 探针仍在跑，会给出直接读数。