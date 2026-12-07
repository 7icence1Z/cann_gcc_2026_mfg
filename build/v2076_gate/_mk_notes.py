import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
head = io.open(os.path.join(ROOT, 'build/v2076_gate/_notes_head.md'),
               encoding='utf-8', newline='').read()
par = io.open(os.path.join(ROOT, 'ops/radius/v2074-c5-slab-c4-wb/NOTES.md'),
              encoding='utf-8', newline='').read()

out = []
fence = False
n_dem = 0
for line in par.split('\n'):
    s = line.lstrip()
    if s.startswith('```'):
        fence = not fence
        out.append(line)
        continue
    if not fence and len(line) > 1 and line[0] == '#' and line[1] == '#':
        out.append('#' + line)
        n_dem += 1
        continue
    if not fence and len(line) > 0 and line[0] == '#' and line[1] == ' ':
        out.append('#' + line)
        n_dem += 1
        continue
    out.append(line)
demoted = '\n'.join(out)

txt = head.rstrip('\n') + '\n\n' + demoted.lstrip('\n')
if not txt.endswith('\n'):
    txt += '\n'

# 反引号/控制字符体检（AGENTS §7-1c）
ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
dst = os.path.join(ROOT, 'ops/radius/v2076-c4c5-design-a/NOTES.md')
io.open(dst, 'w', encoding='utf-8', newline='\n').write(txt)

raw = io.open(dst, 'rb').read()
print('demoted headings =', n_dem)
print('bytes =', len(raw))
print('CRLF  =', raw.count(b'\r\n'))
print('ctrl  =', ctrl)
print('backtick count =', txt.count('`'))
