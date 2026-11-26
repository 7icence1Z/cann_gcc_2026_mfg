# v782-o0row

- 血统：`v780-cellsfill`（md5 `909338209B1316868610EA8D28C6CCEA`）⇒ 本包 md5 `F1B08A82B0A3E3C78635B09096EB670B`，168020 B（+2113）。
- 唯一变量：`RadiusCellExact` 删掉 3 处 `a.o0[base+count]=i;`（命中路径 −cnt 次 64 位 GM 存），改为 `RadiusCellGroup` 末尾按查询整行重建 `o0` 行（int32 模板 `[1,0,1,0...]` × `Muls` ⇒ 低字 i / 高字 0，尾部 `Duplicate(-1)`，≤3 槽标量补，最后一次整行 `DataCopyPad`）。v780 的铺底只留 `o1` 半边。新增入口闸 `a.k>256` fail-closed（模板区止于 int32 1024，不与 `o1` 行撞）。
- 前置事实（今日真机）：`v781-probe-{muls32,adds32,cast32}` 三发各 `mismatches=0/768000` ⇒ int32 `Muls`/`Adds` 运行时标量 + `Cast(float→int32)` 全部可用（AGENTS §0.5「4/4 RE」是 `driver27` 假读数）。
- 预期：pipe_dense 538 µs 中写回占 56%、其中一半是 `o0` ⇒ 目标 **−20%~−28%**；稀疏档同理（按命中数比例）。
- 预登记判据：pipe_dense **< 480 µs** 且 pipe_sparse **< 200 µs**，两例 `mismatches=0`；判题机 c4 **< 560 µs** 或 c5 **< 270 µs** 才算赢；µs 四格劣化 > 5% 视为税（cells 臂不进它们的路，理论 0）。
- 未发（等真机 A/B）。
