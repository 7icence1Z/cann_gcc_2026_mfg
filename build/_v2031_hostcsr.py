import io
p = 'ops/radius/v2031-big-leap/op_host/radius.cpp'
L = open(p, encoding='utf-8').read().splitlines()
out = []
for i, l in enumerate(L, 1):
    if 'CSR' in l or 'csr' in l:
        out.append('%d %s' % (i, l))
io.open('build/_v2031_hostcsr.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
print(len(out))
