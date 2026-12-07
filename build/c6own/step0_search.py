# -*- coding: utf-8 -*-
# c6own Step 0: 复算 v2335 L4310-L4337 的三态搜索（只读，不改任何东西）
# c6: D=2, k=17, n=5184, m=15232, fp32, !seg, bn=40
def al32(x):
    return (x + 31) & ~31

def search(m, n, kk, DD=2, FP16=False, haloG=False, f16s=False):
    kW = ((kk & 7) != 0)                     # L4219
    rst = ((kk + 7) & ~7) if kW else kk       # L4238
    kk8 = rst
    npA = 3 if DD == 2 else 4                 # L4262
    nqA = 4 if DD == 2 else 5                 # L4263
    pStep = al32(4 * n)                       # L4258
    pSE = pStep
    qStep = al32(4 * m)                       # L4261
    stB_kW = al32(4 * rst * m)                # L4266
    gO = m * kk * 8                           # L4278
    gsC = [32, 24, 16, 12, 8]                 # L4283
    log = []
    ci0 = 0
    picked = False
    out = None
    for ci in range(ci0, 5):
        cp = (gsC[ci] * gsC[ci] + 7) & ~7      # L4312
        hB = 40 * 8 * 4 + 2 * 40 * cp * 4      # L4313
        plA = (2 * al32(2 * n) + pSE) if f16s else (npA * pSE)   # L4314
        hN = 1 if f16s else 2                  # L4315
        for hi in range(hN):
            hO1c = True if f16s else (hi == 1)
            sN = 2 if kW else 1
            for si in range(sN):
                stg = (si == 0)
                stBc = al32(4 * rst * m) if (kW and stg) else 0
                qsMin = 0 if (kW and stg) else nqA
                qs = nqA
                while qs >= qsMin:
                    a0 = qs * qStep + plA + (0 if hO1c else hB) + stBc
                    a1 = (hB if hO1c else 0) + (nqA - qs) * qStep
                    ok = (a0 + 32 <= gO) and (a1 + 32 <= gO)
                    log.append((gsC[ci], cp, hO1c, stg, qs, a0, a1, ok))
                    if ok and not picked:
                        picked = True
                        out = dict(G=gsC[ci], C=cp, hInO1=hO1c, qInO0=qs,
                                   stB=stBc, kScal=(kW and not stg))
                    qs -= 1
                if picked:
                    break
            if picked:
                break
        if picked:
            break
    return out, gO, rst, kW, qStep, npA, nqA, plA, hB, log

for tag, (m, n, kk) in [("c6", (15232, 5184, 17)),
                        ("c4", (18568, 20480, 64)),
                        ("c3", (8192, 16384, 64))]:
    for fp16 in ([False, True] if tag == "c3" else [False]):
        out, gO, rst, kW, qStep, npA, nqA, plA, hB, log = search(m, n, kk, 2, fp16, False, fp16)
        print("=== %s  m=%d n=%d k=%d fp16=%s  kW=%s rst=%d gO=%d qStep=%d" % (tag, m, n, kk, fp16, kW, rst, gO, qStep))
        for (G, cp, hO1c, stg, qs, a0, a1, ok) in log:
            print("   G=%-2d C=%-4d hO1=%-5s stg=%-5s qs=%d a0=%9d a1=%9d  %s  (a0 slack %8d, a1 slack %8d)"
                  % (G, cp, hO1c, stg, qs, a0, a1, "PICK" if ok else "fail", gO - a0, gO - a1))
        print("   ->", out)
