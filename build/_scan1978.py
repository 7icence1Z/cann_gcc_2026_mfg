import io, sys, re
sys.stdout.reconfigure(encoding='utf-8')
def load(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')
L = load('ops/radius/v1978-all8-clean/op_kernel/radius.cpp')
print('v1978 lines', len(L))
for i,l in enumerate(L,1):
    if re.search(r'v1975|v1978 · M4|RadiusUbDirect|模板|===== \[', l):
        print(i, l[:110])
