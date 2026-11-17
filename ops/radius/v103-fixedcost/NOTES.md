# v103-fixedcost —— 零扫描探针：测**纯固定开销**

## 它是什么

与 v102 只差一个参数：扫描区间从 `a.n` 改成 `0`。于是每条查询只做：

1. 整段输出刷 `-1`（`RadiusFillRange`，v89 已验）；
2. 读 `y[i]` 的 3 个坐标；
3. 不扫任何 x 点。

⇒ 测得的时间 = **launch + block 调度 + tiling + 整段刷 + 每查询固定成本**，不含任何距离计算。

## 预期与读法

- **必然判定**：用例 1 Wrong Answer（golden 有 291 个命中，我们全 -1）⇒ 用例 2–8 Skipped。
  这是**故意的**，`ranking_submission_mode = "best"` ⇒ 不会拉低已记录分，只耗一次配额。
- **读 `time_us`**：
  - 若 ≈ 5 µs ⇒ 用例 1 的 42.5 µs 里 37 µs 是扫描 ⇒ 提速全部要靠向量化（见 `docs/research/us_roofline.md`）。
  - 若 ≈ 20 µs 或更高 ⇒ 固定开销本身就是大头，先做固定开销（同步/启动/tiling）收益更大。
- 该读数还给出一条**上界**：任何实现都不可能快于它 ⇒ 可以用来判断 tbest 9.16 µs 是否含有可压缩的固定成本。

## 本地门禁

```
RADIUS_SEG=1 RADIUS_BXMODE=0 RADIUS_FULLSKIP=1 RADIUS_POLICY=full
→ 预期大量不一致（全 -1），属探针；S1/S2/S3/S5 必须全绿
```
