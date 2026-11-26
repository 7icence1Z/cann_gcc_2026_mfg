# v779-taildma-dbg

- 血统：`v776-pairgrid`（md5 `4D4AF140D1D7394F749EC0CB1A14B70B`）⇒ 本包 md5 `70D03CDA77933073F103C3D68BFF43BA`，166896 B（+2406）。
- 唯一变量：`RadiusCellGroup` 末尾的尾部空槽回填，逐槽标量 GM 存 -> 常驻 `-1` 铺底区 + 每查询 2 次 `DataCopyPad`（另加 `RadiusQueryCells` 里一次性 `Duplicate` 铺底、入口 `a.k>1024` fail-closed 闸、`RadiusCellUB` 多一个 8 KB 槽）。
- 依据：`2_roxy/qianyucloud/DECOMP_1124.md` —— cells 臂在判题密度下写回占 56%，其中 84% 是尾部空槽（≈108 次标量 GM 存/查询 ≈ 24 cycle/次 ⇒ ≈2.6k cycle/查询）。
- 为什么不是已闭方向：v649/v650 改的是 `RadiusGridScan` 的 `!bs` 回退路径（c4/c5 不走它），本函数从未被任何炮碰过；`Duplicate` 只用常量 `-1`（v626 证过的形态），不碰 int32 算术/Gather/And（11-24 三条真机 RE 已判死）。
- 预期：c4/c5 −20%~−40%（写回 2.6k -> ~0.1k cycle/查询），c6 同向小幅；µs 四格应零影响（代码不在它们路径上）。
- 预登记判据：判题机 c4 **< 550 µs** 或 c5 **< 270 µs** 才算赢；任一 µs 格劣化 > 5% 视为税、要回滚。
- 未发（等判题读数）。
