import random

LONG = (1 << 62)


def simulate(m, k, bn, off):
    e = m * k
    ph0 = ((64 - off) & 63) >> 3
    ph1 = (ph0 - (e & 7)) & 7
    segs = []
    for bid in range(bn):
        qs0 = m * bid // bn
        qs1 = m * (bid + 1) // bn
        if bid == 0:
            lo0 = 0
        else:
            lo0 = min(qs0 * k + ((ph0 - qs0 * k) & 7), e)
        hi0 = min(qs1 * k + ((ph0 - qs1 * k) & 7), e)
        if bid == bn - 1:
            hi0 = e
        if bid == 0:
            lo1 = min(ph1, e)
        else:
            lo1 = min(qs0 * k + ((ph1 - qs0 * k) & 7), e)
        hi1 = min(qs1 * k + ((ph1 - qs1 * k) & 7), e)
        if bid == bn - 1:
            hi1 = e
        if lo0 > hi0:
            lo0 = hi0
        if lo1 > hi1:
            lo1 = hi1
        qa0 = LONG
        qa1 = 0
        if lo0 < hi0:
            qa0 = lo0 // k
            qa1 = (hi0 + k - 1) // k
        if lo1 < hi1:
            t0 = lo1 // k
            t1 = (hi1 + k - 1) // k
            qa0 = min(qa0, t0)
            qa1 = max(qa1, t1)
        if qa0 < 0:
            qa0 = 0
        if qa1 > m:
            qa1 = m
        if qa0 < qa1:
            segs.append((qa0, qa1, lo0, hi0, lo1, hi1, bid))
    # s1 (only if ph1>0 and last-core-row0 non-empty)
    for (qa0, qa1, lo0, hi0, lo1, hi1, bid) in list(segs):
        if ph1 > 0 and hi0 == e and lo0 < hi0:
            b1 = min(ph1, e)
            q1 = min((b1 + k - 1) // k, m)
            if q1 > 0:
                segs.append((0, q1, 0, 0, 0, b1, 999))
            break
    r0 = {}
    r1 = {}
    for qa0, qa1, lo0, hi0, lo1, hi1, bid in segs:
        for i in range(qa0, qa1):
            for c in range(k):
                s = i * k + c
                if lo0 <= s < hi0:
                    r0.setdefault(s, set()).add(bid)
                if lo1 <= s < hi1:
                    r1.setdefault(s, set()).add(bid)
    miss0 = sorted(set(range(e)) - set(r0))
    miss1 = sorted(set(range(e)) - set(r1))
    multi0 = sorted([s for s, v in r0.items() if len(v) > 1])
    multi1 = sorted([s for s, v in r1.items() if len(v) > 1])
    return miss0, miss1, multi0, multi1


bad = []
random.seed(7)
cases = []
for m in list(range(1, 25)) + [40, 75, 100]:
    for k in list(range(1, 20)) + [32, 33, 40, 64, 65]:
        for bn in {1, max(1, m // 4), max(1, m // 2), m}:
            for off in range(0, 64):
                cases.append((m, k, bn, off))
random.shuffle(cases)
for (m, k, bn, off) in cases[:60000]:
    miss0, miss1, mu0, mu1 = simulate(m, k, bn, off)
    if miss0 or miss1 or mu0 or mu1:
        bad.append((m, k, bn, off, miss0[:6], miss1[:6], mu0[:6], mu1[:6]))
print("checked", min(len(cases), 60000), "cases; failing:", len(bad))
for b in bad[:15]:
    print(b)
