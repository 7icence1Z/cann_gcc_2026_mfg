import io, sys
sys.stdout.reconfigure(encoding='utf-8')
def load(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')
B = load('ops/radius/v1942-cells-novs/op_kernel/radius.cpp')
out=[]
for i in range(80,100): out.append('%4d|%s' % (i,B[i-1]))
out.append('...Process-head')
for i in range(2455,2490): out.append('%4d|%s' % (i,B[i-1]))
out.append('...cells-callsite')
for i in range(2310,2345): out.append('%4d|%s' % (i,B[i-1]))
out.append('...entry')
for i in range(2640,2699): out.append('%4d|%s' % (i,B[i-1]))
io.open('build/_anch3.txt','w',encoding='utf-8',newline='\n').write('\n'.join(out))
print('ok')
