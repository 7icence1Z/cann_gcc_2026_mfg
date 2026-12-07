import io, sys, re
sys.stdout.reconfigure(encoding='utf-8')
def load(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')
L = load('ops/radius/v1978-all8-clean/op_kernel/radius.cpp')
for i,l in enumerate(L,1):
    if 2750 <= i <= 3150:
        print('%4d|%s' % (i, l))
