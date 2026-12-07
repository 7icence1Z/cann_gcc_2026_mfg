import io, sys
sys.stdout.reconfigure(encoding='utf-8')
def load(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')
L = load('ops/radius/v1978-all8-clean/op_kernel/radius.cpp')
out=[]
for i in list(range(2840,2946)):
    out.append('%4d|%s' % (i,L[i-1]))
io.open('build/_ub_mid.txt','w',encoding='utf-8',newline='\n').write('\n'.join(out))
print('ok')
