import io
p = 'ops/radius/v2031-big-leap/op_kernel/radius.cpp'
L = open(p, encoding='utf-8').read().splitlines()
out = []
for i in range(3855, 3975):
    out.append('%d %s' % (i + 1, L[i]))
io.open('build/_v2031_tb8.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
print('ok')
