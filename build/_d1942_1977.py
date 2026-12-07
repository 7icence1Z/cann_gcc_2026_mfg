import io, difflib, sys
sys.stdout.reconfigure(encoding='utf-8')
def load(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')
base = load('ops/radius/v1942-cells-novs/op_kernel/radius.cpp')
p77  = load('ops/radius/v1977-cells-t2-d3/op_kernel/radius.cpp')
print('base lines', len(base), 'v1977 lines', len(p77))
sm = difflib.SequenceMatcher(None, base, p77, autojunk=False)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    print('%-8s base[%d:%d] v1977[%d:%d]  (%d -> %d lines)' % (tag, i1+1, i2, j1+1, j2, i2-i1, j2-j1))
