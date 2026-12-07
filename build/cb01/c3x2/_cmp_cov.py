import io

for tag in ('v1300', 'v1310'):
    p = r'build/cb01/c3x2/_cov_%s.txt' % tag
    t = io.open(p, encoding='utf-8', errors='replace', newline='').read().split('\n')
    print('=' * 20, tag, 'lines', len(t))
    for i, l in enumerate(t):
        s = l.strip()
        if ('B 趟' in s) or ('A 趟' in s) or s.startswith('n16385-d2-k32') or s.startswith('dense-d3-n1025') \
                or s.startswith('f16-d3-n4097-k32') or s.startswith('f16-d2-n2049-k4') or s.startswith('packofl') \
                or s.startswith('dense-f16-d2-n4097') or s.startswith('dense-d2') or s.startswith('n2049-d2-k16'):
            print('  %4d| %s' % (i + 1, s[:150]))
