import io, os, glob

# ① 控制字符 / mojibake 体检（除 \n \t）
bad_files = []
for f in glob.glob('**/*.md', recursive=True):
    if '.git' in f or 'node_modules' in f or f.startswith('refs'):
        continue
    t = io.open(f, encoding='utf-8', newline='').read()
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    rep = t.count('\ufffd')
    if ctrl or rep:
        bad_files.append((f, len(ctrl), rep, sorted(set(hex(ord(c)) for c in ctrl))))
for f, n, rep, cs in bad_files:
    print('CTRL %-58s ctrl=%d repl=%d %s' % (f, n, rep, cs[:6]))
if not bad_files:
    print('① 全部 .md 控制字符/mojibake: 干净')

# ② v322 / v323 / v324 NOTES 的章节
for p in ['ops/radius/v322-unprobe/NOTES.md', 'ops/radius/v323-batchfirst/NOTES.md',
          'ops/radius/v324-nospin/NOTES.md', 'ops/radius/v320-spincal/NOTES.md']:
    t = io.open(p, encoding='utf-8', newline='').read()
    heads = [l.strip() for l in t.split('\n') if l.startswith('## ')]
    print('\n%s  (%d B)' % (p, len(t.encode('utf-8'))))
    for h in heads:
        print('   ', h[:80])

# ③ LEDGER.md 的对账章节
t = io.open('ops/radius/LEDGER.md', encoding='utf-8', newline='').read()
lines = t.split('\n')
print('\nLEDGER.md 章节：')
for i, l in enumerate(lines, 1):
    if l.startswith('## ') or l.startswith('# '):
        print('   %4d %s' % (i, l[:80]))
