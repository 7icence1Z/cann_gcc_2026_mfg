import io, sys
sys.stdout.reconfigure(encoding='utf-8')
def load(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')
L = load('ops/radius/v1978-all8-clean/op_kernel/radius.cpp')
out=[]
for i in list(range(3010,3116)):
    out.append('%4d|%s' % (i,L[i-1]))
io.open('build/_ub_mid2.txt','w',encoding='utf-8',newline='\n').write('\n'.join(out))
print('ok')
