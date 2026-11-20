# -*- coding: utf-8 -*-
"""修夜间报告两处：(1) §1 第 5 条"四个包全部门禁 PASS"对 v235 不成立；(2) 资产表补 v242-robust。"""
import io

P = 'build/overnight/REPORT_1118_MORNING.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t

old1 = """5. **真正的进展在"实现窟窿"上**：这一夜发现并修好了四个题面明文要求、而我们原本没做到的地方
   （`D ≥ 4`、`by > bx`、**bf16 完全没实现**、`r` 未平方），四个包全部门禁 PASS、A 组零回归、B 组真分岔取证（§5）。"""
new1 = """5. **真正的进展在"实现窟窿"上**：这一夜发现并修好了四个题面明文要求、而我们原本没做到的地方
   （`D ≥ 4`、`by > bx`、**bf16 完全没实现**、`r` 未平方），四个包都做了 A 组零回归 + B 组真分岔取证（§3.4）。
   ⚠️ 门禁口径要说准：`v236` / `v241` / `v242`(退掉第三处修复的版本) 是 `RESULT: PASS`；
   **`v235` 的 S6 是 FAIL**，原因不是它写错，而是 `cell_diff` 的用例矩阵里**没有"`by > bx` 退回全量环绕"这一语义格**，
   它唯一能落到的格（`wrap-attrlocal-global-scan`）在 `case04 (bx=2, by=3)` 上必然差 48 个元素
   （这 48 个元素恰好就是"`v218` 整批吐 `(-1,-1)`"的那 6 个查询）。⇒ **这个 FAIL 是"矩阵没有这一格"，不是"实现错了"**，
   合并包 `v242` 继承同一个 FAIL，并且在 `by ≤ bx` 时是**逐字节等于 `v218`** 的死代码。"""
assert t.count(old1) == 1
t = t.replace(old1, new1)

old2 = """**留（按用途）**
| 用途 | 包 | 理由 |
|---|---|---|
| 主交付候选 | **`v218-wrapscan`** | 用例 1 最快（`35.653 µs`）、语义最"像题面"（全量池 + 环绕扫描 + first-K） |
| 覆盖率修复（建议合并） | `v241-bf16` + `v236-dgeneric` + `v235-bxfallback` | 三者互不冲突：dtype / D / `by>bx` 三个正交域，各自 A 组零回归 |"""
new2 = """**留（按用途）**
| 用途 | 包 | 理由 |
|---|---|---|
| 主交付候选 | **`v218-wrapscan`** | 用例 1 最快（`35.653 µs`）、语义最"像题面"（全量池 + 环绕扫描 + first-K） |
| **稳健版（已合并好，可直接发）** | **`v242-robust`** | = `v218` + bf16 + 通用 D + `by>bx` 兜底；kernel `23097 B` md5 `D600F101038E872BBEB76F64A74E1E9F`，4 件 `31627 B`；**A 组 54/54 与 `v218` 逐字节相同**、B 组 bf16 6/6 / `D∈{1,4,5,6,8}` 12/12 / `by>bx` 8/8、C 组 42/42 rc=0；门禁 `FAIL` **只在 S6**（同上，矩阵缺那一格）。要换成 PASS 版一条命令：`python build/_v242_io/flip_nofix3.py --keep`（跑完自动还原） |
| 三处修复的单点包 | `v241-bf16` / `v236-dgeneric` / `v235-bxfallback` | 单变量取证用；合并版已涵盖 |"""
assert t.count(old2) == 1
t = t.replace(old2, new2)

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print(P, '->', len(b), 'B')
