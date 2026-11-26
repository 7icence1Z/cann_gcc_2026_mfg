# v791-seg3m

- 血统：`v784-utable32`（kernel md5 `1E4C94B33E72944ED468D35C0991F6EA` → 本包 `39066F406DDED8507A00951375D1D9F8`，+5186 B），host / tiling 一字未动。
- **唯一变量**：`RadiusRunRange` 标量 seg 循环之前加一条带闸的 `RadiusGridScan`；臂返回后由新增 `RadiusSegFix` **按 host 门重建整行**（`bhead` / `probe` / 环绕 三支全实现），`cnt==k`、`cnt>64` 交回 `RadiusScanQuery` 重扫。
- 依据：`[判]` c4 631.9 / c6 387.5 µs，每点 ~31/~42 ns vs 向量 ~4.9 ns/点；`[机]` 同形状单批 23.28 µs vs 2 批 746 µs；`[机]` v790 三分支探针（单批三臂全进、2 批一臂未进）；`[码]` `ubEnd` 无 k 项、`gate322` 对 c4/c6 成立。
- 预登记判据：① `_suite_vec` 29/29；② 真机 `j4s2`（fp32 D2 m=28 k=64 n=20480，2 批）746 → **< 100 µs**；③ 判题 8/8 Pass、precision 全 1 且 c4、c6 双降（期望 c4 631.9 → < 200，c6 387.5 → < 100）。
- 未发（等发炮）。
