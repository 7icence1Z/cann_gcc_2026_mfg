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
    if ph1 > 0:
        for (qa0, qa1, lo0, hi0, lo1, hi1, bid) in list(segs):
            if hi0 == e and lo0 < hi0:
                b1 = min(ph1, e)
                q1 = min((b1 + k - 1) // k, m)
                if q1 > 0:
                    segs.append((0, q1, 0, 0, 0, b1, bid))
                break
    lines = {}
    for qa0, qa1, lo0, hi0, lo1, hi1, bid in segs:
        for i in range(qa0, qa1):
            for c in range(k):
                s = i * k + c
                if lo0 <= s < hi0:
                    A = s
                    lines.setdefault((off + 8 * A) // 64, set()).add(bid)
                if lo1 <= s < hi1:
                    A = e + s
                    lines.setdefault((off + 8 * A) // 64, set()).add(bid)
    multi = sorted([ln for ln, v in lines.items() if len(v) > 1])
    return multi, e


bad = []
random.seed(11)
cases = []
for m in list(range(1, 33)) + [40, 64, 75, 100, 256]:
    for k in list(range(1, 25)) + [31, 32, 33, 40, 63, 64, 65]:
        for bn in {1, 2, 3, 5, max(1, m // 3), max(1, m // 2), m}:
            for off in range(0, 64):
                cases.append((m, k, bn, off))
random.shuffle(cases)
N = 80000
for (m, k, bn, off) in cases[:N]:
    multi, e = simulate(m, k, bn, off)
    if multi:
        bad.append((m, k, bn, off, multi[:5]))
print("checked", min(len(cases), N), "failing (line shared by >1 core):", len(bad))
for b in bad[:10]:
    print(b)
