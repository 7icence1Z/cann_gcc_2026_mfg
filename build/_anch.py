import io, sys
sys.stdout.reconfigure(encoding='utf-8')
def load(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')
M1 = load('ops/radius/v1965-all8-breakthrough/op_kernel/radius.cpp')
B  = load('ops/radius/v1942-cells-novs/op_kernel/radius.cpp')
P77= load('ops/radius/v1977-cells-t2-d3/op_kernel/radius.cpp')
out=[]
def show(L, a, b, tag):
    out.append('--- %s [%d..%d] ---' % (tag, a, b))
    for i in range(a, b+1):
        out.append('%5d|%s' % (i, L[i-1]))
show(M1, 2504, 2510, 'v1965 segvec head')
show(M1, 2540, 2562, 'v1965 segvec tail / hdr')
show(M1, 2626, 2632, 'v1965 smalldirect head')
show(M1, 2900, 2908, 'v1965 smalldirect tail')
show(M1, 3384, 3392, 'v1965 entry head')
show(M1, 3514, 3523, 'v1965 entry tail')
show(B, 2020, 2026, 'v1942 smalldirect head')
show(B, 2210, 2219, 'v1942 smalldirect tail')
show(B, 2649, 2658, 'v1942 entry head')
show(B, 2693, 2699, 'v1942 entry tail')
show(B, 1717, 1725, 'v1942 cellfast head')
show(B, 1778, 1790, 'v1942 cellfast tail')
show(P77, 1717, 1725, 'v1977 cellfast head')
show(P77, 1962, 1972, 'v1977 cellfast tail')
io.open('build/_anch.txt','w',encoding='utf-8',newline='\n').write('\n'.join(out))
print('done')
