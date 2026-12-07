# -*- coding: utf-8 -*-
"""Write ops/radius/v1003-mix/NOTES.md (LF only)."""
import io, os

ROOT = r'D:\cann_gcc_2026_mfg'
NOTES = '''# v1003-mix —— 新臂（一遍精确）⊕ v940 老臂，按批次形状派发

**血统（两段，必须分开写）**
- **新臂**：`ops/radius/v1002-zero` 的 `RadiusZeroTry`，那是**从零写的、非派生**（19 550 B，
  已过 66 例语义门 + 变异体）。
- **其余全部**：`ops/radius/v940-c2vec/op_kernel/radius.cpp` 的**逐字原件**（134 063 B），
  由 `build/groundzero/gen_v1003.py` 机械拷贝。本文件 = 144 881 B = 老包 + 10 818 B 新臂 + 1 行钩子。
  **没有手抄、没有改写老路径的任何一个字节** —— `_golden_cmp` 对 v940 的 8/8 逐字节相同就是这个事实的证明。

- sid：**未发**

## 1. 唯一变量：派发

`RadiusRunRange` 函数体第一行插入：

```
if (RadiusZeroTry<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
```

`RadiusZeroTry` 自检全过才接管，否则「一行都不写」并返回 false，调用方**原样**落回 v940 老臂：

| 条件 | 值 | 谁需要 |
|---|---|---|
| 单批 | `bx==1 && by==1` | c2（`bx>1`）/c8（`by>1`）走老臂，保住 7.240 / 7.297 |
| 写守卫满区间 | `a0<=0 && a1<=0 && b0>=E && b1>=E` | 老臂的接缝行/分段几何可能只交给本核半行槽，新臂只会整行写 ⇒ 必须拒 |
| `k` 整行对齐 | `0 < k <= 128` 且 `k % 4 == 0` | 整行 `DataCopy` 的 32 B 槽起点（AGENTS §4 第 1 条） |
| 表能摊薄 | `n >= 4096` 且 `(q1-q0)*n >= 16384` | 新臂的解交错表长 ∝ `min(n,2048)`；摊不薄就不启用 |
| 无自剔除 | `!ignore_same_index` | `j==i` 剔除不赌 |
| 有命中可能 | `r2 > 0` | `r=0` 整段留空，老臂已对 |

## 2. 为什么不是已闭方向

- 新臂删掉的是 `GatherMask` 与 `rsvdCnt` 回读（=「每查询一次 V→S」整项），
  `v653-bitscan` 只证了「段宽不是成本项」，**没有**证「位扫描替代压实」；
- 写回走「UB 整行模板 + 一次 `DataCopy`」，正是 AGENTS §0.5 第 4 条明写**没测过**的那条
  （与 `v381~v384`/`v604`/`v606`/`v608` 的「空槽预填 / 换一种批量 DataCopy」不是一件事）；
- 解交错表仍是标量 `SetValue`（不赌 int32 向量算术，§0.5 已 4/4 RE），长度按 `min(n,2048)`；
- FMA / fp16 打包 / 块 AABB / 一维 F2 桶 / 标量 qgrid / `v380-notab` 跨步 DMA：一个都没用。

## 3. 预期增益 `[UNVERIFIED]`

c2/c8 **与在榜逐字节同输出 ⇒ 时间也应同在榜读数**（7.240 / 7.297）；
c4/c5/c6 走新臂，预期 585→230~350 / 267→200~300 / 386→300~380 μs；
c1/c3/c7 若表摊得薄则走新臂（8.5 / 70 / 9 量级），否则自动落回老臂 ⇒ **不硬碰**。

## 4. 预登记判据（一格都不许事后改）

| 判据 | 通过线 | 不过的含义 |
|---|---|---|
| **c2 = 7.240 ±0.4、c8 = 7.297 ±0.4** | 必须与在榜同档 | 派发/守卫判据写错了，老臂根本没接管 |
| c4 ≤ **350 μs** | −40% | 「建候选单价 = 干净 op 的 3.5×」前提为假 ⇒ 换阶段拆分论点作废 |
| c5 ≤ **210**、c6 ≤ **350 μs** | 各 −20% | 同上 |
| c1 ≤ **9.2**、c3 ≤ **72.0**、c7 ≤ **9.3 μs** | 不许退化 | 若这三格没走新臂 ⇒ 属正常（判据是"不许退化"，不是"必须变快"） |
| 三格（c4/c5/c6）至少一格 −25% | — | 一格没动 ⇒ 本设计族关闭，不再花额度 |

## 5. 本地门禁

| 门 | 结果 |
|---|---|
| `_suite_vec.py` | PASS 29/29 |
| `_suite_cells.py` | PASS 8/8 |
| `_suite_seg.py` | PASS 13/13 |
| `_golden_cmp.py v940-c2vec v1003-mix` | **PASS 8/8 逐字节相同** |
| `_prefire_check.py` | PASS |
| `lint_aicore_cast.py` | OK |
| 变异体（`CompareScalar(mk,…)` 的 `LE`→`LT`） | vec 套件应失败（证明新臂在跑、不是死分支） |
'''
p = os.path.join(ROOT, 'ops', 'radius', 'v1003-mix', 'NOTES.md')
io.open(p, 'w', encoding='utf-8', newline='\n').write(NOTES)
bad = [c for c in NOTES if ord(c) < 0x20 and c not in '\n\t']
print('NOTES.md', len(NOTES.encode('utf-8')), 'B  ctrl=%d' % len(bad))
assert not bad
