import io
p = 'ops/radius/v2031-big-leap/op_kernel/radius.cpp'
L = open(p, encoding='utf-8').read().splitlines(True)
out = []
i = 0
while i < len(L):
    if L[i].lstrip().startswith('//'):
        j = i
        while j < len(L) and L[j].lstrip().startswith('//'):
            j += 1
        n = j - i
        if n >= 10:
            sz = sum(len(x.encode('utf-8')) for x in L[i:j])
            out.append((sz, i + 1, j, L[i].strip()[:70]))
        i = j
    else:
        i += 1
out.sort(reverse=True)
tot = sum(x[0] for x in out)
res = ['blocks %d  total %d B' % (len(out), tot)]
for sz, a, b, s in out[:40]:
    res.append('%7d  L%-6d-%-6d (%3d)  %s' % (sz, a, b, b - a + 1, s))
io.open('build/_v2031_cblocks.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(res))
print(len(out), tot)
