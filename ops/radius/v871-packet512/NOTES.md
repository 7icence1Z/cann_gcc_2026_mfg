# v871-packet512

血统 `v870-slim-mech`（131 316 B）→ 本包 131 488 B，md5 `812746DFE8B15B8A42B3C4FC2600A7E4`，CRLF 0。相对 v848 净 **−2 616 B**。

## 唯一变量
`op_kernel/radius.cpp` L1453：`static constexpr int slab = 2048, packet = 2048, ...` → **`packet = 512`**。
（`slab` 仍 2048，组尺寸仍 512，格数 `nc` 仍 40/80，一行未动。）

## 为什么这是机制而不是旋钮
`RadiusCellGroup` 把「球内的点」逐 slab 累积进 `u.packed`，**一到 `u.packet` 就 flush** 给 `RadiusCellExact`；
而 `RadiusCellExact` 开头已有现成的 `if (count == a.k) { continue; }` —— **查询一旦满 K，后续 packet 完全不参与**。
问题在于 `packet = 2048` 时，一个格通常只有 **1 个** packet（实测 `build/_count_cells.py`：`exact=80`，即每格恰好一次）
⇒ 这条跳过逻辑**一次都触发不了**，每条查询无论如何都把整个 2048 的 packet 扫完。

判题密度 10~20% ⇒ 2048 个候选里有 200~400 个命中，而 k=64 只需要其中最早的那 64 个
⇒ **约 3/4 的向量算术是在算根本用不到的候选**。降到 512 后：
第一个 packet 就有 ~50~100 个命中，多数查询就此满 K，其后的 packet 被整条跳过。

**顺序不变（契约关键）**：packet 只改变「何时刷新缓冲」，缓冲始终按**全局点索引升序**累积
⇒ 第一个 packet 内的前 64 个命中就是全局前 64 个 ⇒ first-K 逐槽同值。等价性由 8/8 + 29/29 兜住。

**为什么不复现 v865 的失败**：v865 把**组尺寸** 512→128，导致「每组扫全量 n」的遍数 ×4 ⇒ 滤波项 +259 cycle/查询，赢了精确复核却输掉总时。
本包**不动组尺寸、不动 `slab`** ⇒ 每核全量扫描遍数仍 `ceil(nc/40)=2` ⇒ 滤波项一分不涨。

## 成本预判（预登记）
- 收益项：每查询候选对 `≈2048 → ≈2×512`（首包 512 + 第二包余量）⇒ 快路径 6 条向量算术按比例缩短。
  v848 实测 `F ≈ 1968 cycle/查询`；v867 已扣掉 474（逐读校验）⇒ 剩 ≈1490，其中向量算术占大头。
- 支出项：flush 次数 `C/512`（约 4~6 倍），每次进入 `RadiusCellExact` 的固定开销 + 每查询一次
  `counts.GetValue`(7.4 cycle) ⇒ 摊到 325 条查询/格上约 **10~30 cycle/查询**，比收益小一个量级以上。
- **预登记判据**：c4 ≤ 520 µs 且 c5 ≤ 230 µs 才算机制成立（同二进制重复性 ±1.5%、ms 格 ±2~3 µs）。
  若反向外推（c4 > 603.6，即比 v867 更慢）⇒ 说明快路径的成本不在「候选数 × 向量算术」，
  而在 per-packet 固定开销（`PipeBarrier`/`Cast`/`DataCopyPad`），届时把 `u.packet` 回调并改攻固定开销。

## 门禁
`_suite_cells` **8/8 A==B PASS**、`_suite_vec` **29/29 PASS**、`_prefire_check --parent=v870-slim-mech` ⇒ `[OK] 0 err / 0 warn`（差分 2 行）。

- **sid**：见 `build/shotlog.tsv`。
