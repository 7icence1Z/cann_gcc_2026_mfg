# v844-probe-yread2

**纯加法探针：测「每格前导里那些标量 GM 读」的单价。未发炮。**

## 指纹

- 血统 `ops/radius/v810-rowdma2-nof2`（md5 `90E5445CA0792DA1BBB4E034989BDB11`，131379 B）
- 本包 md5 `6DFF3240A4623DFCA9D423C8FCBE9F49`，132192 B（+813 B，全是注释 + 6 行）
- 生成 `build/cloud24_mk844.py`

## 唯一变量

`RadiusCellGroup`（L1597）的每格前导循环里，在 `u.counts.SetValue(q,0);` 之后**再加一遍**
`RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),r0,r1,r2)`，值写入局部变量后**丢弃**。
防优化：`if (r0 == 1.2345678e35f) { u.counts.SetValue(q,u.counts.GetValue(q)); }` —— 该常量
在判题数据里不可能出现（坐标量级 ≤ 1e2），且命中分支是自赋值 ⇒ **命中也零副作用**。

## 为什么这是一条干净的成本读数

- 值不参与任何计算、不改任何 UB 状态 ⇒ **输出逐字节相同**（预期 8/8 Pass、precision 全 1）。
- 指令层面只增加：1 次 `u.rows.GetValue`（UB，~3 cycle）+ DD 次标量 GM 读 + 1 次浮点比较。
- ⇒ **Δt = 每核 nq 次标量 GM 读的价**：c4 ≈ 650 次/核、c5 ≈ 128 次/核（c6 不进 cells 臂，应为 0）。
- 若 Δt 读不出来（< 2 µs），说明这些读已被硬件流水吃掉 ⇒ 「查询点改异步小 DMA」这条线当夜关闭。

## 预登记判据

- `c4 − v810 ≥ 25 µs` ⇒ **贵**：立刻做 `v845`（每查询一次 tiny `DataCopyPad`、整格只同步一次）。
- `c4 − v810 ≤ 10 µs` ⇒ **便宜**：这条线关闭，记入 FACTS 已闭方向。
- 任何格 WA / precision<1 ⇒ 探针自身有问题，读数作废（先查 CSE 是否被编译器吃掉：若 Δt≈0 且
  反汇编里只有一处读，说明编译器把第二次读合并了）。

## 门禁

`_suite_vec` 与 `_suite_cells` 必须全 PASS（纯加法，语义不变）。
