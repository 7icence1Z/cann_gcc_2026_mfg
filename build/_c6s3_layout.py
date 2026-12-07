# -*- coding: utf-8 -*-
# Model of v2183 L4069-4196 layout search (DD==2, FP16=false, !halo).
import itertools, collections

GS = [32, 24, 16, 12, 8]

def r32(x):
    return (x + 31) & ~31

def layout(m, n, k):
    """returns dict or None (picked==False)"""
    kW = (k & 7) != 0
    kAln = (k & 3) != 0
    qa = ((2 if (k % 2 == 0) else 4) if kAln else 1)
    gO = m * k * 8
    o1A = (8 * m * k) % 32 == 0          # (m*k) % 4 == 0
    pStep = r32(4 * n)
    qStep = r32(4 * m)
    npA, nqA = 3, 4
    pSE = pStep
    stB = 0
    f16s = False
    pHB = r32(2 * n)
    planeXY = pSE
    G, C, hInO1, qInO0 = 32, 1024, False, 4
    if k <= 64:
        picked = False
        for ci in range(5):
            cp = (GS[ci] * GS[ci] + 7) & ~7
            hB = 40 * 8 * 4 + 2 * 40 * cp * 4
            plA = npA * pSE
            hN = 1 if (f16s or (not o1A)) else 2
            for hi in range(hN):
                hO1c = True if f16s else (hi == 1)
                qsMin = nqA
                for qs in range(nqA, qsMin - 1, -1):
                    a0 = qs * qStep + plA + (0 if hO1c else hB) + stB
                    a1 = (hB if hO1c else 0) + (nqA - qs) * qStep
                    if a0 + 32 <= gO and a1 + 32 <= gO:
                        G, C, hInO1, qInO0 = GS[ci], cp, hO1c, qs
                        picked = True
                        break
                if picked:
                    break
            if picked:
                break
        if not picked:
            return None
    histB = 40 * C * 4
    phOff = 1280
    hB = phOff + 2 * histB
    o = 0 if hInO1 else (phOff + 2 * histB)
    sx = o; o += planeXY
    sy = o; o += planeXY
    sj = o; o += pSE
    qx = o; o += qStep
    qy = o; o += qStep
    qj = o; o += qStep
    cn = o; o += qStep
    return dict(G=G, C=C, hInO1=hInO1, qs=qInO0, hB=hB, gO=gO, o1A=o1A, a0=o, o1=o1A,
                kW=kW, qa=qa, histB=histB, qhOff=phOff + histB, end=o)

def sLen_range(C):
    cg = C >> 3
    v = set()
    for bid in range(40):
        c0 = ((cg * bid) // 40) << 3
        c1 = ((cg * (bid + 1)) // 40) << 3
        v.add(c1 - c0)
    return sorted(v)

print("=== control: c4-like (k=64) ===")
for (m, n) in [(10000, 20000), (16000, 20000), (40000, 24575)]:
    r = layout(m, n, 64)
    print((m, n, 64), r)

print()
print("=== control: c5-like DD==3 fixed (C=1728/1000) not modelled (DD!=2) ===")

print()
print("=== c6 domain: m>=12288, k in 1..32 non-mult-8, n in [4096,8192) ===")
combos = collections.defaultdict(list)
ms = [12288, 12290, 13000, 16384, 20000, 40000, 80000, 131072, 163840]
ns = [4096, 4097, 6000, 8191]
ks = [k for k in range(1, 33) if k % 8 != 0]
for m in ms:
    for k in ks:
        for n in ns:
            r = layout(m, n, k)
            if r is None:
                combos[('none',)].append((m, n, k))
            else:
                combos[(r['G'], r['C'], r['hInO1'], r['o1A'])].append((m, n, k))
for key in sorted(combos, key=lambda t: str(t)):
    v = combos[key]
    print(key, 'count=%d' % len(v), 'examples=', v[:6])

print()
print("=== exact boundary: smallest m*k that still fits, per k (n=8191) ===")
for k in ks:
    for m in range(1024, 200001, 2):
        pass
    lo = None
    for m in range(1024, 40001):
        if layout(m, 8191, k) is not None:
            lo = m
            break
    print('k=%2d  min m for pick = %s  (m*k>=65536 needs m>=%d)' % (k, lo, (65536 + k - 1) // k))
