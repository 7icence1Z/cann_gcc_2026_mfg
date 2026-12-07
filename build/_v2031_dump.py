import io
p = 'ops/radius/v2031-big-leap/op_kernel/radius.cpp'
L = open(p, encoding='utf-8').read().splitlines()
out = []
out.append('==== SMALLDIRECT ====')
for i in range(2870, 2912):
    out.append('%d %s' % (i + 1, L[i]))
out.append('==== ENTRY ====')
for i in range(5330, 5455):
    out.append('%d %s' % (i + 1, L[i]))
io.open('build/_v2031_uniwin.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
print('ok')

