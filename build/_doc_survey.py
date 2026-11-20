import io, os
pats = ['7/8', '1of8', '129 炮', '129炮', '剩 12', '0.69375', '用例 8', '全 Pass', '8/8']
for f in ['AGENTS.md', 'README.md', 'build/overnight/FIRE_1119.md', 'ops/radius/LEDGER.md',
          'ops/radius/SHOTS.md', 'ops/radius/CONTRACT.md',
          'docs/05-radius-复盘-1of8到7of8-20261120.md',
          'build/overnight/BREAKTHROUGH_1119.md']:
    if not os.path.exists(f):
        print('MISSING', f)
        continue
    t = io.open(f, encoding='utf-8', newline='').read()
    print('%-56s %7d B  lines=%d' % (f, len(t.encode('utf-8')), t.count('\n') + 1))
    for p in pats:
        n = t.count(p)
        if n:
            print('     %-10s x%d' % (p, n))
