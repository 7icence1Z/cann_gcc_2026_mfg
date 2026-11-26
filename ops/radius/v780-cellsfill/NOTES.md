# v780-cellsfill

- 血统：`v776-pairgrid`（md5 `4D4AF140D1D7394F749EC0CB1A14B70B`）⇒ 本包 md5 `909338209B1316868610EA8D28C6CCEA`，165907 B（+1417）。
- 唯一变量：`RadiusCellGroup` —— 删掉末尾 `for (j=counts[q]; j<k; ++j) o0/o1=-1` 的逐槽标量回填，改成开跑候选前把这批查询的两行整行铺 `int32 -1`（一次 `Duplicate(stage,2048)` + 每查询 2 次 `DataCopyPad`）。另加 `RadiusCellUB.stage`（178*1024，8 KB）与入口 `a.k>512` fail-closed 闸。
- 为什么成立：一查询只属一格 ⇒ 一行恰被一次 Group 调用写一次；`counts` 只在同一次调用的候选分包间累积。
- 依据：`2_roxy/qianyucloud/DECOMP_1124.md` 实测 标量写回 56%（其中 84% 是尾部空槽，≈108 次标量 GM 存/查询）。
- 真机预演（千域云 910B2，`driver2` 40 reps，pipe_sparse m=6000 K=64 n=20000 D=2 fp32）：
  同一机制的 32 B 子段版本 364.98 -> **212.68 µs（−41.7%）**但 verify 0.6% 错；把 DMA 换回逐槽标量写即 0 mismatch ⇒ 错在子段落盘，故本包改成整行（512 B 对齐、一个落盘单位）。
- 预期：c4/c5 −25%~−40%，c6 同向；µs 四格零影响（代码不在其路径上）。
- 预登记判据：判题机 c4 **< 550 µs** 或 c5 **< 270 µs** 才算赢；任一 µs 格劣化 > 5% 视为税。
- 未发（等判题读数）。
