# v855-gateB

**A/B 双 gate 假说只留 B 组（位型数组形态），删掉 A 组（计数形态）。`v854-gateA` 的镜像备胎。**

## 指纹

- 血统 `ops/radius/v848-clamp-gridpair`（md5 `1E7E00167D5DD706CEC44EC74213F31D`，134104 B）
- 本包 md5 `97503BD3776C24B8D6CCCCAA5C9185E7`，133472 B（**-632 B**）
- 生成 `build/cloud24_mk855.py`
- 改动点：`RadiusVecGateScan`（v848 L641-645 / L659-661）与 `RadiusVecGateScanHalf`（L830-833 / L847-849），各一份。

## 何时发本包

- **只在 `v854-gateA` 出现 WA 时发**（⇒ 证明 B 组是真的、A 组是死重）。
- 若 `v854` 8/8 Pass ⇒ A 组是真的，本包作废（不要为了"两边都试"浪费一发）。

## 唯一变量

把「两组 gate 假说 OR」降成「B 组一组」，标量侧从 4 读 4 比降成 2 读 2 比。

## 预期与预登记判据（`[UNVERIFIED]`）

- 与 `v854-gateA` 完全同构：体积 −632 B（按 `FACTS.md` §12.14 的 **−0.64 均分/KB** ⇒ +0.40 均分），
  每组查询少 1 次 `WholeReduceMax`（c1/c2/c3/c7/c8 五格走这条路径），c3 预期 −2%~−6%。
- **兑现**：8/8 Pass、prec 全 1，c3 ≤ 71.7 µs 或均分 ≥ 33.0。
- **作废**：任一格 WA ⇒ 两种 mask 形态**都不是**单独可行（那只能说明它们是**互补**的，即真机某条路径只在部分 lane/落点上返回非零）
  ⇒ 这条线当场关死，两组必须同时保留，写进 FACTS。

## 门禁

`_suite_vec` 29/29、`_suite_cells` 8/8（shim 两种形态都有实现 ⇒ PASS 不能证明真机哪一组是真的）。
