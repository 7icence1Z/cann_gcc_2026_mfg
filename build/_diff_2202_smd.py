import difflib
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

A = r'D:\cann_gcc_2026_mfg\ops\radius\v2202-c5-cidfold\op_kernel\radius.cpp'
B = r'D:\cann_gcc_2026_mfg\ops\radius\v2474-t4tab\op_kernel\radius.cpp'

la = open(A, 'rb').read().decode('utf-8').replace('\r\n', '\n').split('\n')
lb = open(B, 'rb').read().decode('utf-8').replace('\r\n', '\n').split('\n')

sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)


def owner_idx(lines, idx):
    for i in range(idx, -1, -1):
        if '__aicore__' in lines[i] and '(' in lines[i]:
            return i
    return 0


WANT = sys.argv[1] if len(sys.argv) > 1 else 'RadiusSmallDirect'
FUNC = [i for i, l in enumerate(la) if '__aicore__' in l and WANT in l and '(' in l][0]
NEXT = None
for i in range(FUNC + 1, len(la)):
    if '__aicore__' in la[i] and '(' in la[i]:
        NEXT = i
        break
print('FUNC %s at v2202 L%d .. L%d' % (WANT, FUNC + 1, NEXT))

for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    o = owner_idx(la, i1)
    if not (FUNC <= o < NEXT):
        continue
    print('\n===== %s  v2202 L%d..L%d  ->  v2474 L%d..L%d =====' % (tag, i1 + 1, i2, j1 + 1, j2))
    for k in range(max(0, i1 - 3), i2):
        print('  -%5d | %s' % (k + 1, la[k][:150]))
    for k in range(j1, j2):
        print('  +%5d | %s' % (k + 1, lb[k][:150]))
