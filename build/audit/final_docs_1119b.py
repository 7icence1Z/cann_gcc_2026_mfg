# -*- coding: utf-8 -*-
"""第二轮：AGENTS 中部状态块 / DOCS_INDEX SHOTS 行 / CONTRACT 措辞。"""
import io

def rd(p):
    t = io.open(p, encoding='utf-8', newline='').read()
    assert '\r' not in t, p
    return t

def wr(p, t):
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
    print(f'  ok {p}  {len(t.encode("utf-8"))} B')

# 1) AGENTS.md 中部的 94 炮状态块
P = 'AGENTS.md'
t = rd(P)
old1 = ('**04 Radius 已连跑 94 炮（`build/shotlog.tsv` 94/94 三要素齐全，`python tools/shots_verify.py` exit 0）：'
        '用例 1 稳定 Pass（36–56 µs，tbest 9.163 ⇒ 约 4×），用例 2 从未到 1.0 ——')
new1 = ('**04 Radius 已连跑 111 炮（`build/shotlog.tsv` 111 行，`python tools/shots_verify.py` ⇒ `OK 台账三要素 111 / 111`）：'
        '用例 1 稳定 Pass（**96/111**，最近 **26 发连续**，38–56 µs，tbest 9.163 ⇒ 约 4×），用例 2 从未到 1.0 ——')
assert old1 in t
t = t.replace(old1, new1, 1)

old2 = ('**额度：11-18 用尽 50/50；11-19 发了 2 发（第 93、94 炮：`0.05625` / `0.225`），剩 48。'
        '节奏下限 10 min（见下方 10:06 块）。🛑 11-19 00:3x 用户决定不再发炮。**')
new2 = ('**额度：11-18 用尽 50/50；11-19 用 **19** 发（第 93–111 炮），**剩 31**。节奏下限 10 min（见下方 10:06 块）。'
        '🛑🛑 **11-19 15:5x 终局停炮**：结算与交接见 [`build/overnight/SETTLE_1119.md`](build/overnight/SETTLE_1119.md)。**')
assert old2 in t
t = t.replace(old2, new2, 1)
wr(P, t)

# 2) DOCS_INDEX.md SHOTS 行
P = 'build/DOCS_INDEX.md'
t = rd(P)
old = '（现 **94 炮**全量表，到 `v279` 11-19 00:10；'
new = '（现 **111 炮**全量表，到 `v298` 11-19 15:44；'
assert old in t
t = t.replace(old, new, 1)
wr(P, t)

# 3) CONTRACT.md 措辞（去掉双括号）
P = 'ops/radius/CONTRACT.md'
t = rd(P)
old = ('>   **全部已被 111 炮取代**（2026-11-19 15:5x 终局停炮，'
       '见 [`SETTLE_1119.md`](../../build/overnight/SETTLE_1119.md)）（`v115` 的 `0.70` 是**当时那一炮的抽签**，不是天花板）。')
new = ('>   **全部已被 111 炮取代**（`v115` 的 `0.70` 是**当时那一炮的抽签**，不是天花板）；'
       '2026-11-19 15:5x 已终局停炮，结算见 [`SETTLE_1119.md`](../../build/overnight/SETTLE_1119.md)。')
assert old in t
t = t.replace(old, new, 1)
wr(P, t)
print('DONE')
