# REPORT —— Cube GEMM 候选过滤器（04 Radius）

**一句话**：这一族在精度上是干净的（`ε = 4(2D+1)u·R² + (D+2)u·r²`，判题密度下放行放大 `ρ ≤ 1.01`，见 `GEMM_FILTER_FEASIBILITY.md` §1），死因是数据通路——`L0C→UB` 在本工具链是 `ReportNotSupport` 空实现、AIC 唯一出口是 GM，而 `workspace_bytes = 0` 把 GM scratch 永久禁掉 ⇒ `d̃²` 只能 4 B/对（f32，唯一能证 ε 的宽度）借 `out` 当环过 GM 两趟，四格账面最好/中值 = **c4 0.92/0.57、c5 0.56/0.35、c6 1.36/0.90、c3 1.11/0.75**（c3 已含 `out` 容量逼出的 blockDim=10 惩罚）⇒ **四格全不成立**，最可能的死因是"必须先把整个距离矩阵物化出 AIC"，而现行实现的最优之处恰恰是它从不物化。
