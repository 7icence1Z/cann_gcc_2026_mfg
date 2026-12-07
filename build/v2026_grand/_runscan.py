import sys
p = 'build/v2026_grand/blk/csr_block.txt'
ls = open(p, encoding='utf-8', newline='').read().split('\n')
runs = []
cur = None
for i, l in enumerate(ls):
    s = l.strip()
    isc = s.startswith('//') or s == ''
    if isc:
        cur = [i, i] if cur is None else [cur[0], i]
    else:
        if cur:
            runs.append(tuple(cur)); cur = None
if cur:
    runs.append(tuple(cur))
tot = 0
for a, b in runs:
    by = sum(len(ls[k].encode()) + 1 for k in range(a, b + 1))
    tot += by
    print('L%4d-%4d %6d B %3d lines | %s' % (a + 1, b + 1, by, b - a + 1, ls[a][:70]))
print('TOTAL comment/blank bytes:', tot, 'of', len('\n'.join(ls).encode()))
