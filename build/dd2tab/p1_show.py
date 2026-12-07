import io, sys

CASES = [
    (r'ops\radius\v2561-nettab\op_host\radius.cpp', 225, 262),
    (r'ops\radius\v2560-capon\op_host\radius.cpp', 228, 272),
    (r'ops\radius\v2564-nettabcap\op_host\radius.cpp', 225, 266),
]

for p, a, b in CASES:
    t = io.open(p, encoding='utf-8', newline='').read().split('\n')
    print('=' * 24, p, 'lines=%d' % len(t))
    print('\n'.join('%d: %s' % (i + 1, l) for i, l in enumerate(t[a - 1:b], a - 1)))
