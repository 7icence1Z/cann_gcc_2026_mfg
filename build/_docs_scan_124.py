# -*- coding: utf-8 -*-
"""收尾：① 修 AGENTS.md 指针块的缩进；② 扫一遍"活文档"里是否还留着 111 炮 / 从未到 1.0 / 停炮。"""
import io
import re

P = 'AGENTS.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t


def reindent(m):
    return '\n'.join(l[4:] if l.startswith('    > ') else l for l in m.group(0).split('\n'))


i = t.index('    > **🧳 2026-11-19 19:5x')
j = t.index('> # 🔴 2026-11-18 17:1x', i)
blk = t[i:j]
fixed = '\n'.join(l[4:] if l.startswith('    > ') else l for l in blk.split('\n'))
t = t[:i] + fixed + t[j:]
assert '    > ' not in t.split('📍 题面行号口径')[0], '还有残留缩进'
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('AGENTS.md 指针块缩进已修，%d B' % len(t.encode('utf-8')))

print('\n=== 活文档里的陈旧表述扫描 ===')
PAT = re.compile(r'111 炮|111/ 111|111 / 111|从未到 ?1\.0|从未 ?`?1\.0|终局停炮|结构性死锁')
for p in ['AGENTS.md', 'README.md', 'build/DOCS_INDEX.md', 'build/overnight/FIRE_1119.md',
          'build/overnight/SETTLE_1119.md', 'ops/radius/SHOTS.md', 'ops/radius/CONTRACT.md']:
    try:
        s = io.open(p, encoding='utf-8', newline='').read()
    except FileNotFoundError:
        print('  (缺) %s' % p)
        continue
    hits = [n + 1 for n, l in enumerate(s.split('\n')) if PAT.search(l)]
    print('  %-34s %d 处 %s' % (p, len(hits), hits[:12]))
