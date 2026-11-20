# -*- coding: utf-8 -*-
"""Bring AGENTS.md's status block in line with shot 39 (v268-gated) and align the
fire-time wording in the two record files with the ledger's 17:25:12."""
import io
import os

def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()

def write(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)

def qc(tag, p):
    t = read(p)
    ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('%-26s bytes=%-7d ctrl=%d CR=%d' % (tag, len(t.encode()), len(ctrl), t.count('\r')))
    assert not ctrl and t.count('\r') == 0

# ---------------- shotlog-time alignment ----------------
NOTES = os.path.join('ops', 'radius', 'v268-gated', 'NOTES.md')
t = read(NOTES)
old = 'sid `6afd6ef885ad43bbe0dfce0b`，发射时刻 `2026-11-18 17:25:10`（`shots.py` 记 17:25:10）。'
new = ('sid `6afd6ef885ad43bbe0dfce0b`，发射时刻 `2026-11-18 17:25:10`'
       '（平台 `create_time`；`build/shotlog.tsv` 记 `17:25:12`，差 2 s 属工具口径差）。')
assert old in t
write(NOTES, t.replace(old, new))
qc('NOTES.md', NOTES)

# ---------------- AGENTS.md ----------------
A = 'AGENTS.md'
t = read(A)
reps = [
    # 1. 顶部状态行
    ('**04 Radius 已连跑 83 炮（`build/shotlog.tsv` 83/83 三要素齐全，`python tools/shots_verify.py` exit 0；11-18 当日 41 炮）',
     '**04 Radius 已连跑 84 炮（`build/shotlog.tsv` 84/84 三要素齐全，`python tools/shots_verify.py` exit 0；11-18 当日 42 炮）'),
    # 2. 额度行
    ('**额度：11-18 当日已用 41/50（截至 16:47:19 第 38 炮），剩 9 次；节奏下限 10 min（见下方 10:06 块）。**',
     '**额度：11-18 当日已用 42/50（截至 17:25:10 第 39 炮），剩 8 次；节奏下限 10 min（见下方 10:06 块）。**'),
    # 3. 10:06 块
    ('- 当日总额度仍是 **50 次/天**：11-18 已用 **41 次**（截至 16:47:19），剩余 **9 次**；',
     '- 当日总额度仍是 **50 次/天**：11-18 已用 **42 次**（截至 17:25:10），剩余 **8 次**；'),
]
for a, b in reps:
    assert a in t, 'AGENTS: not found -> %r' % a[:50]
    t = t.replace(a, b)

# 4. 在 v267 TLE 警示行后追加第 39 炮结果
old4 = ('**⚠️ 第 38 炮（`v267-onecorerep`，16:47:19）判 TLE，整张用例表被清空 —— 见 '
        '[`build/overnight/FIRE_1118.md`](build/overnight/FIRE_1118.md) §4.49。'
        '「整包单核」这条路线不能用于测量：同字节两发，一发读 `0.81875`、一发全空。**')
new4 = (old4 + '\n'
        '**✅ 第 39 炮（`v268-gated`，17:25:10）规模门控首战：用例 1 回到多核 `38.281 µs`（Pass）、'
        '**8 个用例无 TLE**、用例 2 读 `0.61875`（`11.347 µs`）—— 见 '
        '[`build/overnight/FIRE_1118.md`](build/overnight/FIRE_1118.md) §4.50。**')
assert old4 in t, 'AGENTS: v267 warning line not found'
t = t.replace(old4, new4)

# 5. 17:1x 块追加 ⑤
old5 = ('>    **纪律：包内 `NOTES.md` 只写自己那一炮的 sid；引用别人的炮只用包名。**')
new5 = (old5 + '\n'
        '> ⑤ **用例 2 的 `precision` 固有噪声是 `±0.2`，与核数无关**（第 39 炮实证：`v247` 单核 `0.81875` vs '
        '`v268-gated` 用例 2 同一代码路径 `0.61875`，Δ`= 32/160 = 0.2`；与 `v218` 两发 Δ`0.18125`、'
        '`v236` 两发 Δ`0.225` 同量级）⇒ **单核仪器并不比多核安静**，`v247` 那个 `0.81875` 不是"单核带来的真实水平"；\n'
        '>    ⇒ **一切 `Δ <= 0.05` 的跨炮比较都在噪声垫以下**，不准用来裁决语义/几何分支。'
        '见 [`build/overnight/FIRE_1118.md`](build/overnight/FIRE_1118.md) §4.50。')
assert old5 in t, 'AGENTS: 17:1x block line not found'
t = t.replace(old5, new5)

write(A, t)
qc('AGENTS.md', A)

# 一致性自检
t = read(A)
for pat in ('83/83', '已用 41/50', '11-18 已用 **41 次**', '剩 9 次'):
    print('residual %-24s -> %d' % (pat, t.count(pat)))
print('done')
