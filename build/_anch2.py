import io, sys, re
sys.stdout.reconfigure(encoding='utf-8')
def load(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')
B = load('ops/radius/v1942-cells-novs/op_kernel/radius.cpp')
P77 = load('ops/radius/v1977-cells-t2-d3/op_kernel/radius.cpp')
out=[]
for i,l in enumerate(B,1):
    if re.search(r'GRID_FAR|RadiusLoadPoint|int64_t head = 0|args_\.|GetBlockNum|GetBlockIdx|\boconst\|o0;|o1;', l):
        out.append('%4d|%s' % (i,l))
out.append('--- v1942 1810..1820')
for i in range(1810,1821):
    out.append('%4d|%s' % (i,B[i-1]))
out.append('--- v1977 1964..1975')
for i in range(1964,1976):
    out.append('%4d|%s' % (i,P77[i-1]))
io.open('build/_anch2.txt','w',encoding='utf-8',newline='\n').write('\n'.join(out))
print('ok')
