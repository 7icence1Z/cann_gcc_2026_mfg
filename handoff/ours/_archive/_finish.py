# -*- coding: utf-8 -*-
"""一次性收尾：修正 −8 µs 常数口径 + 重建 MANIFEST。"""
import io
import os

REPO = r'D:\cann_gcc_2026_mfg'
R = [
    ('handoff/ours/01_context/11_numbers_and_score_math.md',
     '- 判题机 µs 读数 ≈ **本机 median − 8 µs**（四次同包对照的常数；只能当量级用）。',
     '- ~~判题机 µs 读数 ≈ 本机 median − 8 µs~~ `[弱]`：**只在真内核那格成立**（c1 形状 30.14→22.34，−7.8）；\n'
     '  空核臂只差 −1.9（15.17→13.283）与 −4.3（→10.893）⇒ **常数依臂而变，不是平移量**。\n'
     '  ⇒ 允许判断量级；**禁止**用它把本机探针换算成判题机读数（"本机 16 ⇒ 判题机 8"是无效推理）。'),
    ('handoff/ours/01_context/12_measured_laws.md',
     '## 定律 3 · 判题机 µs ≈ 本机 median − 8 µs `[中]`\n\n'
     '四次同包对照都是这个常数。只能当量级用：本机 30 µs 的包，判题机大概 22 µs。',
     '## 定律 3 · 判题机 µs ≈ 本机 median − 8 µs **只在真内核那格** `[弱]`（2026-11-20 19:1x 降级）\n\n'
     'c1 形状 30.14 → 22.340（−7.8）吻合；**空核臂**只差 −1.9（15.17→13.283）与 −4.3（→10.893）。\n'
     '⇒ **依臂而变，不许当平移量**：可以说"本机 30 µs 的包判题机大概 22 µs"，\n'
     '不可以说"本机空核 16 µs ⇒ 判题机空核 8 µs"（那会凭空造出一个不存在的解释空间）。'),
    ('handoff/ours/02_tasks/20_T1_launch_cost.md',
     '6. `[中]` 判题机 µs ≈ 本机 median − 8 µs。',
     '6. `[弱]` 判题机 µs ≈ 本机 median − 8 µs —— **只在真内核那格成立**（30.14→22.34）；'
     '空核臂只差 −1.9 / −4.3 ⇒ **不是平移量，别用它换算空核**。'),
    ('handoff/ours/02_tasks/22_T3_evidence_audit.md',
     '| C9 | 判题机 µs ≈ 本机 median − 8 µs | 4 个点、同一批形状 | 中 |',
     '| C9 | 判题机 µs ≈ 本机 median − 8 µs | **只对真内核成立**；空核臂差 −1.9/−4.3（2026-11-20 已降级） | 弱 |'),
]

for p, a, b in R:
    fp = os.path.join(REPO, p)
    s = io.open(fp, encoding='utf-8').read()
    if b in s:
        print('skip', p)
        continue
    assert a in s, 'NOT FOUND: ' + p
    io.open(fp, 'w', encoding='utf-8', newline='\n').write(s.replace(a, b, 1))
    print('ok  ', p)

# MANIFEST 重建
import hashlib

ROOT = os.path.join(REPO, 'handoff')
FOLD = ('ours/_archive', 'ours/_live')
SKIP_EXT = {'.exe', '.o', '.obj'}


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def tree(pref):
    out, folded = [], {}
    for root, dirs, files in os.walk(os.path.join(ROOT, pref)):
        dirs[:] = sorted(d for d in dirs if d != '_out')
        for f in sorted(files):
            if os.path.splitext(f)[1].lower() in SKIP_EXT:
                continue
            p = os.path.join(root, f)
            rp = os.path.relpath(p, ROOT).replace('\\', '/')
            rel_dirs = [d for d in dirs if (rp == '')]
            if any(rp.startswith(x + '/') for x in FOLD):
                k = next(x for x in FOLD if rp.startswith(x + '/'))
                c, bb = folded.get(k, (0, 0))
                folded[k] = (c + 1, bb + os.path.getsize(p))
                continue
            out.append((rp, os.path.getsize(p), md5(p)))
    return out, folded


a, fa = tree('ours')
b, fb = tree('gpt')
L = ['# MANIFEST · handoff/ 文件清单', '',
     '> `ours/` 是我们的研究包（对方只读）；`gpt/` 是对方的唯一可写区；`README.md` 是导航。',
     '> 全部文本为 **UTF-8 + LF**。`_archive/` 与 `_live/` 已折叠。', '',
     '## ours/', '', '| 文件 | 字节 | md5 |', '|---|---|---|']
ta = 0
for rp, sz, h in a:
    ta += sz
    L.append('| `%s` | %d | `%s` |' % (rp, sz, h))
for k, (c, bb) in sorted(fa.items()):
    L.append('| `%s/` （折叠，%d 个文件） | %d | — |' % (k, c, bb))
    ta += bb
L += ['', '## gpt/', '', '| 文件 | 字节 | md5 |', '|---|---|---|']
tb = 0
for rp, sz, h in b:
    tb += sz
    L.append('| `%s` | %d | `%s` |' % (rp, sz, h))
for k, (c, bb) in sorted(fb.items()):
    L.append('| `%s/` （折叠，%d 个文件） | %d | — |' % (k, c, bb))
    tb += bb
L += ['', '**ours/ %d 文件 / %.0f KB；gpt/ %d 文件 / %.0f KB。**'
      % (len(a) + sum(c for c, _ in fa.values()), ta / 1024.0,
         len(b) + sum(c for c, _ in fb.values()), tb / 1024.0), '']
io.open(os.path.join(ROOT, 'MANIFEST.md'), 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
print('MANIFEST ok: ours %d + gpt %d' % (len(a), len(b)))
