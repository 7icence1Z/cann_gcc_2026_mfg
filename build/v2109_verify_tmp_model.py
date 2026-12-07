
import io, re
src = io.open('build/v2104_gate/_run_v2104_child.py', encoding='utf-8').read()
i = src.index('CASES = [')
j = src.index(']', src.index("('c6-k15-d3-fb'"))
body = src[i+len('CASES = ['):j]
cases = []
for line in body.splitlines():
    line = line.strip()
    if not line.startswith('('):
        continue
    mm = re.match(r"\('([^']+)'\s*,([^)]*)\)", line)
    name = mm.group(1)
    vals = [v.strip() for v in mm.group(2).split(',')]
    vals = [v for v in vals if v != '']
    n, m, d, k = int(vals[0]), int(vals[1]), int(vals[2]), int(vals[3])
    r = float(vals[4]); f16, ign, same, hot = [int(v) for v in vals[5:9]]
    hit, wgs, wcp = int(vals[9]), int(vals[10]), int(vals[11])
    cases.append((name, n, m, d, k, r, f16, hit, wgs, wcp))

def model(n, m, d, k, f16):
    kW = (k & 7) != 0
    DD = d
    npA = 3 if DD == 2 else 4
    nqA = 4 if DD == 2 else 5
    pSE = (4 * n + 31) & ~31
    pHB = (2 * n + 31) & ~31
    qStep = (4 * m + 31) & ~31
    F16P = (DD == 2) and bool(f16)
    f16s = F16P and not kW
    gO = m * k * 8
    planeXY = pHB if f16s else pSE
    if DD == 2 and not kW:
        picked = False
        for gs in (32, 24, 16, 12, 8):
            cp = (gs * gs + 7) & ~7
            hB = 40 * 8 * 4 + 2 * 40 * cp * 4
            plA = (2 * pHB + pSE) if f16s else npA * pSE
            a0 = nqA * qStep + plA + (0 if f16s else hB)
            a1 = hB if f16s else 0
            if a0 + 32 <= gO and a1 + 32 <= gO:
                G, C, hInO1 = gs, cp, f16s
                picked = True
                break
        if not picked:
            return None
    elif kW:
        hB = 40 * 8 * 4 + 2 * 40 * 1000 * 4 * 0 + 2 * 40 * 1024 * 4
        C = 1024; G = 32; hInO1 = True
        stB = (4 * ((k + 7) & ~7) * m + 31) & ~31
        sqF = npA * pSE + nqA * qStep
        hB = 40 * 8 * 4 + 2 * 40 * C * 4
        if sqF + 32 > gO or hB + 32 > gO or stB + 32 > gO:
            return None
    else:
        G, C, hInO1 = 10, 1000, False
        stB = 0
        hB = 40 * 8 * 4 + 2 * 40 * C * 4
        a0 = hB + nqA * qStep + npA * pSE + stB
        if a0 + 32 > gO:
            return None
    histB = 40 * C * 4
    phOff = 40 * 8 * 4
    o = 0 if hInO1 else (phOff + 2 * histB)
    o += planeXY; o += planeXY
    if DD == 3: o += pSE
    o += pSE
    o += qStep; o += qStep
    if DD == 3: o += qStep
    o += qStep; o += qStep
    h2B = 16 * C * 4
    h2Off = (o + 31) & ~31
    okh2 = (h2Off + h2B + 32) <= gO
    return dict(G=G, C=C, hInO1=hInO1, o=o, h2Off=h2Off, h2B=h2B, gO=gO, ok=okh2, slack=gO - (h2Off + h2B + 32))

print('%-16s %3s %5s %5s %6s %8s %9s %9s %5s %s' % ('case','hit','G','C','hInO1','gO','o','h2Off','fit','slack'))
bad = []
for (name, n, m, d, k, r, f16, hit, wgs, wcp) in cases:
    r2 = model(n, m, d, k, f16)
    if r2 is None:
        sym = 'FAILCLOSE'
        print('%-16s %3d %5s %5s %6s %8s %9s %9s %5s' % (name, hit, '-', '-', '-', '-', '-', '-', 'n/a'))
        if hit: bad.append((name,'model says failclose but expect hit'))
        continue
    fit = 'Y' if r2['ok'] else 'N'
    print('%-16s %3d %5d %5d %6d %8d %9d %9d %5s %d' % (name, hit, r2['G'], r2['C'], int(r2['hInO1']), r2['gO'], r2['o'], r2['h2Off'], fit, r2['slack']))
    if hit and not r2['ok']: bad.append((name, 'HIST2 guard fails but expect hit'))
    if hit and (r2['G'], r2['C']) != (wgs, wcp): bad.append((name, 'G/C mismatch model=%s expect=%s' % ((r2['G'],r2['C']), (wgs,wcp))))
    if (not hit) and (wgs, wcp) != (0,0): bad.append((name,'expect fail but got G/C'))
print('\nPROBLEMS:', bad if bad else 'none')

