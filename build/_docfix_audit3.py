# -*- coding: utf-8 -*-
"""收尾：README.md §0 天花板行 + AGENTS 97% 残留。"""
import io
ERRS = []
def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        t = f.read()
    assert '\r\n' not in t, p
    return t
def wr(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    with io.open(p, encoding='utf-8', newline='') as f:
        back = f.read()
    assert '\r\n' not in back, p
    bad = [c for c in back if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, (p, bad[:5])
def rep(t, tag, old, new):
    c = t.count(old)
    if c != 1:
        ERRS.append('%s  count=%d  %r' % (tag, c, old[:70]))
        return t
    return t.replace(old, new)

P = 'README.md'
t = rd(P)
t = rep(t, 'RM1',
    '| 结构天花板 | `p_max = 0.85 × 0.99375 = 0.845`；`v247` 的 `0.81875` 已是它的 **97%** |',
    '| 结构天花板 | `p_max = 136/160 = 0.85`（**不要再乘 `0.99375`**，填充率已隐含在活槽集合里）；'
    '`v247` 的 `0.81875` 已是上限的 **96.3%** |')
wr(P, t)
print('→ README.md %d B' % len(t.encode('utf-8')))

P = 'AGENTS.md'
t = rd(P)
t = rep(t, 'AG1',
    '这条矛盾**尚未定案**，别把 97% 当结论。',
    '这条矛盾**尚未定案**，别把 96.3% 当结论。')
wr(P, t)
print('→ AGENTS.md %d B' % len(t.encode('utf-8')))

print('\n===== 未命中 =====')
print('\n'.join(ERRS) if ERRS else '（无）')
