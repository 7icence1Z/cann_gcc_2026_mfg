# -*- coding: utf-8 -*-
"""逐元素对比 t4probe --save 的两份输出，报差异模式（一次性仪器）。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')


def load(p):
    t = io.open(p, encoding='utf-8').read().split()
    E = int(t[0])
    v = [int(x) for x in t[1:1 + 2 * E]]
    return E, v[:E], v[E:2 * E]


def main(a, b, k):
    E, ia, ja = load(a)
    E2, ib, jb = load(b)
    assert E == E2, (E, E2)
    di = [i for i in range(E) if ia[i] != ib[i]]
    dj = [i for i in range(E) if ja[i] != jb[i]]
    print('E=%d  i-plane diff=%d  j-plane diff=%d' % (E, len(di), len(dj)))
    for name, d, va, vb in (('i', di, ia, ib), ('j', dj, ja, jb)):
        if not d:
            continue
        print('-- %s plane: %d diffs' % (name, len(d)))
        for t in d[:8]:
            print('   slot=%d q=%d pos=%d  parent=%d cand=%d' % (t, t // k, t % k, va[t], vb[t]))
        qs = sorted(set(t // k for t in d))
        ps = sorted(set(t % k for t in d))
        print('   queries affected=%d/%d (first %s ... last %s)  positions=%s'
              % (len(qs), E // k, qs[:6], qs[-3:], ps[:12]))
        # 每个受影响查询的差异个数分布
        from collections import Counter
        c = Counter(sum(1 for t in d if t // k == q) for q in qs)
        print('   per-query diff count histogram: %s' % dict(sorted(c.items())[:8]))
    # 逐查询整行对比
    bad = [q for q in range(E // k) if ia[q * k:(q + 1) * k] != ib[q * k:(q + 1) * k]
           or ja[q * k:(q + 1) * k] != jb[q * k:(q + 1) * k]]
    print('rows differing=%d/%d  first=%s' % (len(bad), E // k, bad[:10]))
    from collections import Counter
    print('   j-plane delta (cand-parent) histogram: %s'
          % dict(sorted(Counter(vb[t] - va[t] for t in dj).items())[:12]))
    print('   i-plane delta histogram: %s'
          % dict(sorted(Counter(ib[t] - ia[t] for t in di).items())[:12]))
    if bad:
        q = bad[0]
        print(' row q=%d parent i=%s' % (q, ia[q * k:(q + 1) * k][:10]))
        print(' row q=%d cand   i=%s' % (q, ib[q * k:(q + 1) * k][:10]))
        print(' row q=%d parent j=%s' % (q, ja[q * k:(q + 1) * k][:10]))
        print(' row q=%d cand   j=%s' % (q, jb[q * k:(q + 1) * k][:10]))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 32)
