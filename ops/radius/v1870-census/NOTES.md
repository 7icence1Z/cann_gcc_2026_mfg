# v1870-census —— **探针包 · 永不发炮**（`used`/`al` 计量）

> **状态：未发（sid = 「未发」），且永不发。** 本包含 `fprintf(stderr, ...)`（等价 `PRINTF`），
> 提交面明令禁止；它**没有任何机制改动，也不打算有**。只用于在 hostsim（`bn=40` 判题拓扑）上
> 数清 cells 臂 `RadiusCellExact` 手里到底有多少候选 lane。

## 0. 血统与 md5

- 血统包：**`ops/radius/v1791-small-direct-gm`**（判题机 8/8 Pass、均分 34.58，全仓最高分）
- `op_kernel/radius.cpp`：父包 147 817 B / md5 `849C2E251F4BF0B7F8F81B89C2A31285` ⇒ 本包 = 父包 **+ 4 处探针行**
  （`QC` 每核一行 / `CELL` 每格一行 / `GR` 每 slab 一行 / `EX` 每次 `RadiusCellExact` 一行），其余逐字节相同。
- 其余三个文件与父包逐字节相同（`op_host/radius.cpp` `C281F275…`、`radius_tiling.h` `1036A150…`、
  `tiling_key_radius.h` `C34C69A6…`）。

## 1. 唯一变量

**零机制变量**；四处 `fprintf(stderr, …)`：
1. `RadiusCellExact` 入口（`al` 算出之后）：`EX first nq used al last`
2. `RadiusCellGroup` slab 循环尾：`GR st len al used`
3. `RadiusQueryCells` 的 `RadiusCellUB u;` 之后：`QC m n k qs0 qs1 nc cap slab`
4. `RadiusQueryCells` 的 `RadiusCellRows` 之后：`CELL cell nc epoch size`

## 2. 为什么不是已封方向

不是机制包，不进发炮队列，不占额度。它回答的是一个**判据问题**：
`used`（候选 lane 数）决定 c4/c6 剪枝族的生死（`AGENTS §0.2` 与 lead 的 1635 cycle 拆分）。

## 3. 驱动与读数

```
python -X utf8 -B build\cb01\wroute\census_run.py          # 6 个 case，约 40 s，输出 census_<case>.txt
```
汇总报告：`build/cb01/wroute/census_REPORT.md`。

## 4. 预期增益 / 预登记判据

**收益 = 0（不发）。** 判据（写在跑之前）：
- 若判题密度下 `al p50 ≈ 300~400` ⇒ 候选复核占机身 < 10 % ⇒ **剪枝族判死**；
- 若 `al p50 ≈ 1500~4000` ⇒ 候选复核占机身 ~90 % ⇒ **剪枝族的标的是对的，但要看有没有"不付 op 就能收窄"的机制**。

实测（`half=40`，h≈35≈判题 37）：c4 `al p50 = 1600`、c5 `al p50 = 4032`（c5 顶到 `capacity 4096`）
⇒ **落到第二条**。详见 `census_REPORT.md`。

## 5. 边界

- 这些是**计数量**（次数/宽度），不是时间；不得拿它当性能证据。
- fixture 密度必须对齐判题（`half=40` ⇒ h≈35）；`half=400` 会把 `used` 压低 4.3 倍。
- 本包**不许** `_suite_vec` 通过就当"可发"：它含 `fprintf` ⇒ 提交面违规。
