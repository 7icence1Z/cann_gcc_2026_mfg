import io, re
t = io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp', encoding='utf-8', newline='').read()
print('Gather( total =', t.count('Gather('), ' GatherMask( =', t.count('GatherMask('))
for m in re.finditer(r'Gather\(', t):
    ln = t.count('\n', 0, m.start()) + 1
    s = t[max(0, m.start()-30):m.start()+50].replace('\n', ' \\n ')
    print('%6d  %s' % (ln, s))
