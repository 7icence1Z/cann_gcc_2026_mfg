import io
p = 'ops/radius/v2031-big-leap/op_kernel/radius.cpp'
t = open(p, encoding='utf-8').read()
for nm in ['struct RadiusGridSink', 'inline void RadiusPut2', 'struct RadiusSink']:
    i = t.find(nm)
    print(nm, 'line', t.count('\n', 0, i) + 1)
    j = t.find('\n}\n', i)
    io.open('build/_snip_%s.txt' % nm.split()[1], 'w', encoding='utf-8', newline='\n').write(t[i:j + 3])
