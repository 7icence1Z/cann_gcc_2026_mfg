# c3 换族：fp16 双点打包（半精度前筛 + fp32 精确复核）—— 包 `v2495-c3pack`

## ① 语义裁定：参考实现的 `d2` 是 **fp32**，不是 fp16

`tools/radius_ref.py:15-17` —— `t = x[dd] - y[dd]` 是 fp32 减法，`d2 += t*t` 是 fp32 乘 + fp32 加，
判据 `d2 <= r*r` 全在 fp32；`:83-88` 显式把 fp16 输入**加宽到 fp32** 再进主循环（vector 路 `:693-698`、
标量路 `:759-762`/`:808-811` 同构）；`:1824-1851` 的 fp16 量化边界用例同样在 fp32 域判。
内核同构（`radius.cpp:1031` `Cast(raw, rawH, CAST_NONE, al*DD)`）。

⇒ 半精度 `d2` 的末位与 fp32 **不同** ⇒ 拿半精度掩码直接当命中集**会改命中集**（WA 风险）。
⇒ 本包只能做**保守前筛 + 精确复核**：半精度只决定"候选"，候选再用 fp32 平面重算 `d2` 判命中。
命中集与全 fp32 路径**逐位相同**；扫描序、first-K、空槽 `(-1,-1)` 均不动。

## ② fp16×2 原语清单（每条都有真机来源）

| 原语 | 本包用法 | 真机依据 |
|---|---|---|
| `Cast(fp32→half)` | 每块一次 `c0/c1 → c0h/c1h` | `refs/others/1_submission_1060506pinv/code/op_kernel/pinv_dsl_half_pipeline.h:16-17`（fp32↔half `Cast`）；本文件 L1031 已在跑 |
| `Adds<half>` / `Mul<half>` / `Add<half>` | 5 条链：`(c0h-h0)²`、`(c1h-h1)²`、相加 | 同上 L11（`Muls<half>`）；**本文件基线** `RadiusTile4Scan` 的 `RadiusChainBatch<half>`（L116-135 一带）逐字同款，已随判题包编译 |
| `CompareScalar<...,half,...>` | 前筛掩码 | 同基线 `RadiusChainBatch`；**但本地桩只有 fp32 重载** ⇒ 本包用 `RadiusHalfCmp` 做**能力自检**：真机没有 half 重载就自动退回 fp32 老路（不炸、零收益） |
| `RadiusHalfFromFloat<half>` | 标量 `-y0`、`-y1`、`r²·1.01` 定点成 half | 本文件既有 helper（位级 RNE） |
| `RadiusBandHit<DD>` | 复核：确定命中带 / 精确带 | 本文件 L137-150，Tile4 的 `v2047` 探针同款 |
| `RadiusF32ToF16Bits` | `r²·0.98` 的 half 位型 | 本文件既有 helper |

**没有用**：`MulAddDst`/FMA（禁）、`PairReduceSum`、任何 `unsigned↔float` 强转。

## ③ 预期重复次数下降，以及判题机为什么能兑现

c3 机身 = 每（查询, 块）**6 条向量 op × 32 repeat = 192 repeat**（`build/c3gs/REPORT.md` §2：
`47.19 µs` = 84 943 cycle/核 = 0.536 cycle/(点·查询)，实测 repeat 价 **5.98 cycle**，`al≈2048`）。
一条向量 repeat 吃 256 B ⇒ fp32 只 64 lane、**fp16 128 lane**。换成 half 后同一条链：

```
5 条 half op × 16 repeat = 80    +  half CompareScalar 16  =  96 repeat   （−50 %）
块级 2 条 Cast：2 × 16 = 32 repeat / 块 ÷ nq=9 条查询 ≈ +3.6 repeat/(查询,块)
```

⇒ 机身 47.19 → 23.6 µs；复核 553 命中/核 × ~10 cycle（确定带只读一个 `d2i` 字 + 位型比较）≈ 3 µs；
`t0(40)+prep = 13.738` ⇒ **c3 ≈ 41 µs**（区间 40~45）。
`score`：`41.7/30.554 = 1.365 → ÷0.405465 → +1 → 100/1.7675 = 56.6`（基线 36.7）⇒ **单格 +19.9，均分 +2.49**。

**判题机为什么能兑现**：① 这是**算术族**替换，不是找常数——repeat 数腰斩，与 188 KB UB、核数、写端都无关；
② `al` 从 2048 起按 64 对齐（`(valid+63)/64*64`），half 的 128 lane 粒度与 `al` 的 64 对齐不冲突
（最多浪费 1 个 repeat）；③ 全链**零新增 UB**（`c0h/c1h` 借 `rawH`、`d2h` 借 `d2`、`tth` 借 `tt`）
⇒ `ubEnd`/`wEnd` 不变 ⇒ 不会触发 `ubEnd > 188 KiB ⇒ return false` 的静默改道，也不改 `NB`/`QM`/`blockDim`。

**风险与自动降级**：真机若缺 `CompareScalar<half>` 或 `half::operator+`，`RadiusHalfFast<half>` 为 false
⇒ `hpOK` 恒 false ⇒ **整条分支编译期排除、行为与基线逐字节相同**（零收益，不炸）。

## ④ 预登记（基线 c3 = **60.930 µs**，`tbest` = 30.554，单格 **36.7**）

| c3 读数 | 单格分 | **单格 +a** | **均分 +a/8** | 档 |
|---|---|---|---|---|
| ≤ 34.77（榜首） | 75.8 | +39.1 | +4.89 | 满分 |
| ≤ 40 | 60.1 | +23.4 | +2.92 | 强兑现 |
| **≈41.7（预测）** | **56.6** | **+19.9** | **+2.49** | 预期 |
| ≤ 50 | 45.1 | +8.4 | +1.06 | 最低兑现线（发炮门 +1.0）|

**反证条件**：c3 **≥ 60 µs**（或 `|Δ| ≤ 3 %` = ≤1.83 µs，该量级在 c3 上不可读）⇒ 机制未兑现；
此时先查执行计数（`hpOK` 在 c3 上应触发 40 核 × 9 查询 × 9 块 ≈ 3 240 次），为 0 则判"未执行"而非"无效"。

## ⑤ 门禁（本机）

`run_suite` **34/34 PASS** · `harness_uslean32 --bns=40` **102/102 PASS**（逐核 `ok=40/40`、`Σnq==m`）·
`real_shape_bn40` **3/3 PASS**（`qsum/m` 全等）· `t4probe --align` 与基线**逐字节同**（`ALN` 通过）。
⚠️ **新分支在本机执行 0 次**：本地桩的 `half` 无算术算子、`CompareScalar` 只有 fp32 重载 ⇒
`if constexpr` 整条排除（见 `NOTES.md` §5）。本机只证"旧路未被动过"。
