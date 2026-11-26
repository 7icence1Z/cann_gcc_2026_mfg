# v783-utable

- 血统：`v780-cellsfill`（md5 `909338209B1316868610EA8D28C6CCEA`）⇒ 本包 md5 `8C0F043226A57F7C470E76050198BEF4`，167105 B（+1198）。
- 唯一变量：`RadiusVecGateScan`（L565-568）与 `RadiusVecGateScanHalf`（L751-754）里同一张块内字节偏移表，`VEC_CH(=1024)` 次标量 `SetValue` 换成 8 次种子写 + 7 次 int32 `Adds` 倍增 + 1 次 `Muls`。表内容逐项相同。
- 为什么不是已闭方向：AGENTS §0.5 第 1 条「造表向量化 4/4 RE」的全部 4 条读数产自坏仪器 `driver27`；今日 `v781-probe-{muls32,adds32,cast32}` 在同一台 910B2 上用 `driver2` 各跑 40 reps、`mismatches=0/768000` ⇒ 假读数作废。
- 预期：每核 −0.6~1.1 µs（c1 8.86 / c2 7.42 / c7 9.05 / c8 7.57 的 7~13%）；ms 三格为零（同一固定成本摊薄）。
- 预登记判据：判题机 c1 **< 8.3 µs** 或 c7 **< 8.5 µs** 才算赢；任一格劣化 > 3% 视为税。
- 未发（等真机 A/B）。
