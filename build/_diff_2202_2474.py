import difflib
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

A = r'D:\cann_gcc_2026_mfg\ops\radius\v2202-c5-cidfold\op_kernel\radius.cpp'
B = r'D:\cann_gcc_2026_mfg\ops\radius\v2474-t4tab\op_kernel\radius.cpp'

la = open(A, 'rb').read().decode('utf-8').replace('\r\n', '\n').split('\n')
lb = open(B, 'rb').read().decode('utf-8').replace('\r\n', '\n').split('\n')
print('v2202 lines %d   v2474 lines %d' % (len(la), len(lb)))

sig = re.compile(r'^\s*(?:template\s*<|__aicore__|inline|static\s+\w+\s+\w+\s*\()')


def owner(lines, idx):
    for i in range(idx, -1, -1):
        s = lines[i]
        if '__aicore__' in s and '(' in s:
            return '%d: %s' % (i + 1, s.strip()[:110])
        if re.match(r'^\s*(?:struct|class|namespace)\s+\w+', s):
            return '%d: %s' % (i + 1, s.strip()[:110])
    return '?'


sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
blocks = []
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    blocks.append((tag, i1, i2, j1, j2, i2 - i1, j2 - j1))

print('non-equal blocks: %d' % len(blocks))
add = sum(b[6] for b in blocks if b[6] > 0)
rem = sum(b[5] for b in blocks if b[5] > 0)
print('added %d  removed %d  net %+d' % (add, rem, len(lb) - len(la)))

# group blocks into owning functions
from collections import OrderedDict
grp = OrderedDict()
for tag, i1, i2, j1, j2, na, nb in blocks:
    o = owner(la, i1)
    g = grp.setdefault(o, [0, 0, 0])
    g[0] += 1
    g[1] += na
    g[2] += nb

print('\n--- changed regions by owning function (v2202 line: signature) ---')
for o, (n, na, nb) in sorted(grp.items(), key=lambda kv: int(kv[0].split(':')[0]) if kv[0][0].isdigit() else 0):
    print('%3d blocks  +%-5d -%-5d  %s' % (n, nb, na, o))
