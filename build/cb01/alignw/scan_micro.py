import io

def seg(path, lo, hi):
    L = io.open(path, encoding='utf-8').read().split('\n')
    print('=' * 95)
    print(path, 'L%d-%d' % (lo, hi))
    for i in range(lo, min(hi, len(L)) + 1):
        print(i, L[i - 1].rstrip()[:160])

seg(r'ops/radius/v940-c2vec/op_kernel/radius_tiling.h', 1, 80)
seg(r'ops/radius/v940-c2vec/op_kernel/radius.cpp', 1774, 1800)
seg(r'FACTS.md', 8168, 8200)
