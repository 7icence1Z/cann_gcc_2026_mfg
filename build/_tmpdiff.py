import difflib, io, sys
def rd(p):
    return io.open(p, 'r', encoding='utf-8', newline='').read().split('\n')
a = rd('ops/radius/v2072-t11-combo/op_kernel/radius.cpp')
b = rd('ops/radius/v2091-f1-qbt-csr/op_kernel/radius.cpp')
d = list(difflib.unified_diff(a,b,fromfile='v2072',tofile='v2091',lineterm='',n=6))
sys.stdout.reconfigure(encoding='utf-8')
print('\n'.join(d))
print('LEN', len(a), len(b))
