# -*- coding: utf-8 -*-
"""AGENTS.md 第二轮：消掉内部自相矛盾（§0.0 / §0.1 / §0.4 还在按旧结论说话）。"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
CAP = 65141
P = os.path.join(ROOT, 'AGENTS.md')

REPL = [
    # 1. 绿块尾部与 🧾 块之间补分隔（原归档吃掉了空行）
    ('> ⚠️ 任何"按 `m = 20 / K = 8 / 固定 15% 死槽"去修正式算子"的动作仍然禁止。\n> # 🧾 2026-11-18 13:5x',
     '> ⚠️ 任何"按 `m = 20 / K = 8 / 固定 15% 死槽"去修正式算子"的动作仍然禁止。\n\n> # 🧾 2026-11-18 13:5x'),

    # 2. §0.0 ①② 的指针（绿块已归档）
    ('`row0 = i` 只在 85% 的槽上成立（见顶部 🟢 块）。',
     '`row0 = i` 只在 85% 的槽上成立（见顶部 🆕 块 §一与[归档 §A](build/overnight/ARCHIVE_AGENTS_1119.md)）。'),

    # 3. §0.1 覆盖位置那一行：锚点尺整条轴已判不可裁决
    ('| **覆盖位置（锚点尺，结构量）** | 全表 / `[m/2,m)` / `[0,m/4)` / `[0,3m/8)` / `[m/4,3m/8)` / `[3m/10,2m/5)` | **活槽总数已定案**：`136/160 = 0.85E`；**死槽形状未定**（"连续带 `[0.35,0.50)`"已被第 37 炮否掉，见顶部 🟢 块 §一–§三） |',
     '| **覆盖位置（锚点尺）** | 6 个窗口全打过 | ⛔ **整条轴已判不可裁决**（`v255`–`v271` 共 17 炮，见上方 🔴 18:0x 块）⇒ 只留 `0.85E` 这个**总量**，**几何细节一律不许再用**；原文见[归档 §A](build/overnight/ARCHIVE_AGENTS_1119.md) |'),

    # 4. §0.1 row0 坐标系那一行：v256 的否证要降级
    ('| **`row0` 坐标系** | 全局 `i` / **批内 `i − py[b]`** | 全局 `i` 在 85% 的槽上**已对**；`i − py[b]` 被第 32 炮 `v256` **干净否掉**（全表单变量，只读 `0.0125`）。死槽那 15% 两个都不是 |',
     '| **`row0` 坐标系** | 全局 `i` / 批内 `i − py[b]` | 全局 `i` 在**大多数**槽上对（第 94 炮：前 10 个查询对 9 个）；`i − py[b]` 的否证**已降级**——`v256` 读 `0.0125` 与 `py[0] = 0` **不能同时为真**，见顶部 🆕 块 §二 |'),

    # 5. §0.4 的出炮依据（现在只看 🆕 块 + FIRE_1119）
    ('**现行的出炮依据只看三处**：本文顶部 🔵 块（`u` vs `r` 分解）、`build/overnight/FIRE_1118.md` §4（预登记与分支）、`build/shotlog.tsv`（唯一台账）。',
     '**现行依据**：本文顶部 🆕 块（11-19 现状）+ [`FIRE_1119.md`](build/overnight/FIRE_1119.md)（11-19 逐炮）+ `build/shotlog.tsv`（唯一台账）。🔵 块的 `u`/`r` 分解仍是**分析框架**，但它给出的历史分支已全部结案。'),
]

with io.open(P, 'r', encoding='utf-8', newline='') as f:
    txt = f.read()
orig = txt
for i, (a, b) in enumerate(REPL, 1):
    n = txt.count(a)
    assert n == 1, '第 %d 条锚点命中 %d 次:\n%s' % (i, n, a[:90])
    txt = txt.replace(a, b)

size = len(txt.encode('utf-8'))
assert size <= CAP, '%d > %d' % (size, CAP)
bad = [c for c in txt if ord(c) < 0x20 and c != '\n']
assert not bad
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
print('OK 5 处自相矛盾已消  %d -> %d B (cap %d)' % (len(orig.encode('utf-8')), size, CAP))
