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
            segs.append(('s0', qa0, qa1, lo0, hi0, lo1, hi1, bid))
        if ph1 > 0 and hi0 == e and lo0 < hi0:
            b1 = min(ph1, e)
            q1 = min((b1 + k - 1) // k, m)
            if q1 > 0:
                segs.append(('s1', 0, q1, 0, 0, 0, b1, bid))
    r0 = set()
    r1 = set()
    w0 = {}
    w1 = {}
    for tag, q0, q1, a0, b0, a1, b1, bid in segs:
        for i in range(q0, q1):
            for c in range(k):
                s = i * k + c
                if a0 <= s < b0:
                    r0.add(s)
                    w0.setdefault(s, []).append(bid)
                if a1 <= s < b1:
                    r1.add(s)
                    w1.setdefault(s, []).append(bid)
    miss0 = sorted(set(range(e)) - r0)
    miss1 = sorted(set(range(e)) - r1)
    dbl1 = sorted([s for s, v in w1.items() if len(v) > 1])
    return miss0, miss1, dbl1, ph0, ph1


bad = []
for m in range(1, 17):
    for k in range(1, 17):
        for bn in range(1, m + 1):
            for off in range(0, 64, 8):
                miss0, miss1, dbl1, ph0, ph1 = simulate(m, k, bn, off)
                if miss0 or miss1:
                    bad.append((m, k, bn, off, miss0[:8], miss1[:8]))
print("cases with missing slots:", len(bad))
for b in bad[:20]:
    print(b)
