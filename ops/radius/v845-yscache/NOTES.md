# v845-yscache

**把「每格查询点」的 GM 裸读换成复用分类段已解交错好的 UB 平面。未发炮。**

## 指纹

- 血统 `ops/radius/v810-rowdma2-nof2`（md5 `90E5445CA0792DA1BBB4E034989BDB11`，131379 B）
- 本包 md5 `C4B36493059CAE3E66742591F102135C`，132497 B（+1118 B）
- 生成 `build/cloud24_mk845.py`

## 唯一变量（一处机制，两个落点）

1. `RadiusCellRows` 末段（原 L1512–1515）：取查询下标的同时，把**前 512 条**的坐标写进 `u.ys`
   （`u.ys` 就是精确复核本来要用的 `3×512` float 缓冲，**UB 末端一字节不增**）。
2. `RadiusCellGroup` 前导（原 L1600–1611）：`first+nq <= 512` 时从 `u.ys` 取坐标，否则**原样回退**
   `RadiusLoadPoint` 的 GM 裸读（fail-closed，覆盖 `found>512` 的那些格）。

## 为什么不是已封方向

- 已封的「写回族」（v835/v838/v378/…）动的是**输出侧**的 GM 标量存与 DMA；本包动的是**输入侧**
  「每格查询点」的 GM 标量读，且**不新增任何 API**（只用 `LocalTensor::GetValue/SetValue`，v658 已证真机可用）。
- 与 v839（建候选向量算术）不重叠：那在建候选，这在查询前导。

## 等价性论证（逐条）

1. **同值**：缓存值 = `u.plane(d)` 同一 lane 的 float32，就是本次 `RadiusCellLoad` 解交错的结果；
   `RadiusLoadPoint` 从 GM 读的是同一份源码数据。fp32 同一个 float；fp16 都是
   `half → float`（`Cast(CAST_NONE)` 与 `RadiusHalf2Float` 取值一致）⇒ 逐位同值。
2. **幂等**：`RadiusCellGroup` 原本就对 `u.ys[d*512+q]` 写同一个值。
3. **别名**：读下标 `first+q`、写下标 `q`，`first+q >= q`，被写掉的 `q` 之后不会被读（后续读更大下标）；
   `first==0` 时读写同址同值 ⇒ 幂等。
4. **失效回退**：`found > 512` ⇒ 只有前 512 条被缓存，`first+nq > 512` 的批走原 GM 路径
   ⇒ 任何形状都正确，只是收益打折。

## 预期与预登记判据（全部 `[UNVERIFIED]`）

- 收益上限 = v844 量出的「一次全量标量 GM 读」的价（c4 650 次/核、c5 128 次/核）；
  实现后应拿到其中的大部分，减去分类段新增的 DD×2.5 cycle/条（c4 ≈ 3 µs 量级）。
- **兑现**：`c4 ≤ v810 − 30 µs` ∧ `c5 ≤ v810 − 8 µs` ∧ 8/8 Pass ∧ precision 全 1 ∧ 五个非 cells 格 ±2%。
- **作废**：`c4` 在 ±10 µs 噪声内（说明 GM 裸读本来就便宜，这条线关闭）。

## 门禁

`_suite_vec` 29/29、`_suite_cells` 8/8 必须全 PASS。反证包要求「收窄」型破坏
（放宽盒不会被 cells 套件检出，已实测）。
