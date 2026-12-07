# u1660_show.py -- print each changed region of one package (old text / new text)
import sys, difflib
from pathlib import Path
ROOT = Path(r'D:\cann_gcc_2026_mfg')
BASE = ROOT / 'ops/radius/v940-c2vec/op_kernel/radius.cpp'
p = sys.argv[1]
b = BASE.read_text(encoding='utf-8').splitlines(keepends=True)
o = (ROOT/('ops/radius/%s/op_kernel/radius.cpp' % p)).read_text(encoding='utf-8').splitlines(keepends=True)
sm = difflib.SequenceMatcher(None, b, o, autojunk=False)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    print('#### %s baseL%d-%d pkgL%d-%d' % (tag, i1+1, i2, j1+1, j2))
    print('---- OLD ----')
    sys.stdout.write(''.join(b[i1:i2]))
    print('---- NEW ----')
    sys.stdout.write(''.join(o[j1:j2]))
    print('============')
