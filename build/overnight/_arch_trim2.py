# -*- coding: utf-8 -*-
"""AGENTS.md 第二刀：把与别处重复/已降级的三段压成指针，目标 < 50 KB。"""
import io

P = 'AGENTS.md'
t = io.open(P, encoding='utf-8', newline='').read()

REPL = [
# ① §0.0 两条已降级结论压一行
('''**① "用例 2 的缺口全部在 `row1`，`row0 = i` 已是满分" —— 这句作废。**
`v169` 的 `0.50625` 曾推出"`row0` 命中 `159/159`、`row1` 只命中 `3/159`"。锚点尺实测：`row0 = i` 只在 **85% 的槽**上成立
（死槽占 15%，位置见顶部 14:5x 块），其余 85% 的 `row0` 是 `i`，死槽那 15% 既不是 `i` 也不是 `i − py[b]` ⇒ **缺口是"位置 15% + `row1` 语义"两项，不是一个。**

**② "换窗能把 `row1` 命中率从 2% 抬到 41% 但抬不到 100%" —— 仍可作方向参考**（`v115` 后缀窗 `0.70`）。''',
'''**①② 已降级**：`v169` 的 `0.50625` 曾推出"`row0` 满分、只差 `row1`"——**作废**，`row0 = i` 只在 85% 的槽上成立（见顶部 🟢 块）。
"换窗把 `row1` 命中率抬到 41%"（`v115` 后缀窗）仍可作方向参考。'''),
# ② --seg 死代码那条与 §8.5 重复，压成指针
('''- 🔴 **`tools/radius_hostsim.py --all` 不带 `--seg` 时，`a.seg` 不会按 `(bx>1)` 设**，于是所有 `if (a.seg)` 门控的代码（后缀窗、`xb/xe` 计算、`v198/v192/v195` 全部改在这里）**变成死代码**。症状是"两个包汇总行一模一样（都是 519 用例 / 64 处不一致）"——**这正是纪律 8.3 说的最危险读数**。`prep192` 2026-11-18 00:2x 实测踩到：`v192` 与 `v115` 的 `--all` 汇总行完全相同，换自建 kernel-vs-kernel 对拍（`build/prep192/cmp_builtin.py`）后真实差异是 (2,2) 格 6/8 例有差。⇒ **凡是拿 `--all` 当"与基线逐位相同"证据的结论，必须先确认门控变量不是死代码**（`pre_submit.py` 那条路是带 `--seg` 的，不受影响）。''',
'''- 🔴 **`radius_hostsim.py --all` 不带 `--seg` ⇒ 整族变体退化成同一个包**（详见 §8.5 与 `build/prep192/cmp_builtin.py`）。'''),
# ③ 行号那条与顶部 📍 块重复
('''1. **题面行号**：见 §0 顶部新写的「📍 题面行号口径」。一句话——`data/statements.md` 是 `\\r\\r\\n` 换行，
   于是 `grep`/`read` 口径下 `04 Radius = L242–L312`，`io.open` 默认口径下才是 `L470–L605`；
   上一版把"对的改成错的"了，现已整段重写，`build/_lead_stmtmap_check.py` 改成 `newline=''` 读、**30 条断言 PASS**。''',
'''1. **题面行号**：见 §0 顶部「📍 题面行号口径」（raw-LF `L242–L312`；`build/_lead_stmtmap_check.py` 30 条断言 PASS）。'''),
]

for old, new in REPL:
    assert t.count(old) == 1, old[:50]
    t = t.replace(old, new)

assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print(P, '->', len(t.encode('utf-8')), 'B')
