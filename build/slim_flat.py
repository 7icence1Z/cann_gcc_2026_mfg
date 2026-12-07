# -*- coding: utf-8 -*-
# 注释瘦身（只删"别家包/旧臂历史"注释整行，不碰 v2277 平板臂与任何代码行）
import io, re, sys, hashlib, shutil

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
DRY = '--apply' not in sys.argv
KEEP = (5690, 6050)          # v2277 平板臂正文范围（含投票块），一行都不动
TAG = re.compile(r'\[?v(17|18|19|20|21|22[0-6])[0-9]{2}')
MINLEN = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 110

s = io.open(P, encoding='utf-8', newline='').read()
L = s.split('\n')
keep, drop, cut = [], [], 0
for i, l in enumerate(L):
    ln = i + 1
    t = l.strip()
    ok = (t.startswith('//') and len(l.encode('utf-8')) >= MINLEN - 1
          and not (KEEP[0] <= ln <= KEEP[1]) and TAG.search(t))
    if ok and cut < 3900:
        cut += len(l.encode('utf-8')) + 1
        drop.append((ln, len(l.encode('utf-8')) + 1, t))
    else:
        keep.append(l)
print('删除 %d 行 = %d B（阈值 >= %d B/行）' % (len(drop), cut, MINLEN))
for ln, b, t in drop[:12]:
    print('  L%-5d %4d B %s' % (ln, b, re.sub(r'[^\x00-\x7f]', '#', t)[:90]))
if DRY:
    print('DRY-RUN（加 --apply 才写）')
    sys.exit(0)
shutil.copyfile(P, P + '.bakv7')
body = '\n'.join(keep)
open(P, 'w', encoding='utf-8', newline='').write(body)
b = io.open(P, 'rb').read()
print('after', len(b), 'CRLF', b.count(b'\r\n'), 'BOM', b[:3] == b'\xef\xbb\xbf',
      'md5', hashlib.md5(b).hexdigest())
