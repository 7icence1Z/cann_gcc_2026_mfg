# v785-o0pipe

- 血统：`v780-cellsfill`（md5 `909338209B1316868610EA8D28C6CCEA`）⇒ 本包 md5 `C57B8BA9F62F2FFA809BF5E1991ED1C5`，168152 B（+2245）。
- 唯一变量：`RadiusCellExact` 删掉 3 处 `a.o0[base+count]=i;`（命中路径 −cnt 次 64 位 GM 存）⇒ `RadiusCellGroup` 末尾按查询整行重建 `o0` 行，并做 **1 深流水**（双缓冲 `buf[q&1]`、模板 int32 `[4k,6k)`、`o1` 铺底暂存区挪到 int32 `[6k,8k)`，`WaitFlag<MTE3_S>` 推到下一轮开始⇒DMA 有一整轮时间跑完）。
- 为什么不是已闭方向：v782 用同一机制但**逐查询等 DMA**，真机 pipe_dense 555 µs / pipe_sparse 250 µs（v780 = 206）⇒ 损失全在串行等待上，不是「写端整族无效」。本包只改这一处的流水深度。
- 缓冲账：`8k <= 2048`（k<=256）与现有入口闸 `a.k>256` fail-closed 对齐，**不新增闸**。
- 前置事实：int32 `Muls`/`Adds` 真机可用（`v781-probe-{muls32,adds32,cast32}` 三发 `mismatches=0/768000`）。
- 预期：pipe_dense 550 -> **430~470 µs（−15~−20%）**；稀疏档 ≤ 210 µs（不得比 v780 差）。
- 预登记判据：pipe_dense **< 500 µs** 且 pipe_sparse **< 215 µs**，两例 `mismatches=0` ⇒ 才发炮；判题机 c4 **< 575 µs** 或 c5 **< 285 µs**，µs 四格劣化 ≤ 3%。
- 未发（等真机 A/B）。
