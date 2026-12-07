import difflib, sys, io

def load(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read().split('\n')

a = load(sys.argv[1])
b = load(sys.argv[2])
n = int(sys.argv[3]) if len(sys.argv) > 3 else 3
out = io.open(sys.argv[4], 'w', encoding='utf-8', newline='\n')
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == 'equal':
        continue
    out.write('=== %s  A[%d:%d]  B[%d:%d]\n' % (tag, i1 + 1, i2, j1 + 1, j2))
    lo = max(0, i1 - n); hi = min(len(a), i2 + n)
    for k in range(lo, i1):
        out.write('   %5d| %s\n' % (k + 1, a[k]))
    for k in range(i1, i2):
        out.write(' - %5d| %s\n' % (k + 1, a[k]))
    for k in range(j1, j2):
        out.write(' + %5d| %s\n' % (k + 1, b[k]))
    for k in range(i2, hi):
        out.write('   %5d| %s\n' % (k + 1, a[k]))
    out.write('\n')
out.close()
