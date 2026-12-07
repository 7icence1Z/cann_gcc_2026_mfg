# Spot-simulate the RadiusCsrUB<DD> byte layout for both packages, for every C the
# capacity ladder can pick, and check: (1) each plane fits its own capacity,
# (2) no unintentional pairwise overlap, (3) UB end <= 192512, (4) the DD==3
# layout is bit-identical to the parent (c5 must not move).

def layout(DD, ver, C=None):
    """ver: 'v2180' or 'v2136'. Returns dict name->(off, bytes, lanes)."""
    if DD == 2:
        ccap = 1608 if ver == 'v2180' else 1280
        pcap = 4096
        pcapZ = 2048 if ver == 'v2180' else pcap
        nmax = 1024
        rawL = 1024 if ver == 'v2180' else 1536
    else:
        ccap = 1736
        pcap = 2048
        pcapZ = pcap
        nmax = 1728
        rawL = 3 * 512
    spcap = 2 * nmax
    pblk = 512
    mskB = 512
    qblk = 128

    oPX = 9 * ccap * 4
    oPY = oPX + pcap * 4
    oPZ = oPY + pcap * 4
    oPJ = oPZ + pcapZ * 4
    oDD = oPJ + pcap * 4
    oTM = oDD + pcap * 4
    oMK = oTM + pcap * 4
    oHT = oMK + mskB
    oQC = oHT + pcap * 4
    oQI = oQC + 3 * qblk * 4
    oRW = oQI + qblk * 4
    oHV = oRW + rawL * 4
    oR3 = oHV + 3 * pblk * 2
    oSR = oR3 + 2048 * 4
    oOF = oSR + nmax * 4
    oSA = oOF + nmax * 4
    oSB = oSA + spcap * 4

    if ver == 'v2180':
        srampOff = (1 * ccap * 4) if DD == 2 else oSR
        off8Off = (4 * ccap * 4) if DD == 2 else oOF
        spBOff = (6 * ccap * 4) if DD == 2 else oSB
        spAOff = oSR if DD == 2 else oSA
        ubEnd = (spAOff + spcap * 4) if DD == 2 else (oSB + spcap * 4)
    else:
        srampOff = 5120 if DD == 2 else oSR
        off8Off = 20480 if DD == 2 else oOF
        spBOff = 30720 if DD == 2 else oSB
        spAOff = oSR if DD == 2 else oSA          # parent L3485: DD==2 spAOff = 180736 = oSR
        ubEnd = (spAOff + spcap * 4) if DD == 2 else (oSB + spcap * 4)   # parent L3487: 188928

    T = {}
    for k, nm in enumerate(['cOff', 'cMy', 'cTot', 'qOff', 'qMy', 'qTot',
                            'cAcc', 'qAcc', 'hrow']):
        T[nm] = (k * ccap * 4, ccap * 4, ccap)
    T['ppx'] = (oPX, pcap * 4, pcap)
    T['ppy'] = (oPY, pcap * 4, pcap)
    T['ppz'] = (oPZ, pcapZ * 4, pcapZ)
    T['ppj'] = (oPJ, pcap * 4, pcap)
    T['dd'] = (oDD, pcap * 4, pcap)
    T['tmp'] = (oTM, pcap * 4, pcap)
    T['msk'] = (oMK, mskB, mskB)
    T['hits'] = (oHT, pcap * 4, pcap)
    T['qcb'] = (oQC, 3 * qblk * 4, 3 * qblk)
    T['qif'] = (oQI, qblk * 4, qblk)
    T['raw'] = (oRW, rawL * 4, rawL)
    T['halves'] = (oHV, 3 * pblk * 2, 3 * pblk)
    T['row32'] = (oR3, 2048 * 4, 2048)
    T['sramp'] = (srampOff, ((1280 if DD == 2 else nmax)) * 4, nmax)
    T['off8'] = (off8Off, ((1280 if DD == 2 else nmax)) * 4, nmax)
    T['spA'] = (spAOff, spcap * 4, spcap)
    T['spB'] = (spBOff, spcap * 4, spcap)
    T['hblk'] = (oPX, 8 * 1024 * 4, 8 * 1024)
    T['_meta'] = (ubEnd, 0, 0)
    return T, ccap, pcap, pcapZ, ubEnd, nmax, spcap


def check(DD, ver, label):
    T, ccap, pcap, pcapZ, ubEnd, nmax, spcap = layout(DD, ver)
    names = [k for k in T if k != '_meta']
    errs = []
    if ubEnd > 192512:
        errs.append('ubEnd %d > 192512' % ubEnd)
    # intentional aliases
    ALIAS = {('sramp', 'cMy'), ('off8', 'qMy'), ('hblk', 'ppx'), ('hblk', 'ppy'),
             ('spB', 'cAcc'), ('spB', 'qAcc'), ('ppz', 'ppj')}
    for i, a in enumerate(names):
        ao, ab, _ = T[a]
        for b in names[i + 1:]:
            bo, bb, _ = T[b]
            if ao < bo + bb and bo < ao + ab:
                if (a, b) in ALIAS or (b, a) in ALIAS:
                    continue
                errs.append('OVERLAP %s[%d,%d) x %s[%d,%d)'
                            % (a, ao, ao + ab, b, bo, bo + bb))
    # spB must stay inside the cAcc+qAcc table window (both dead at that time)
    if DD == 2:
        lo, hi = 6 * ccap * 4, 8 * ccap * 4
        so, sb, _ = T['spB']
        if not (so >= lo and so + sb <= hi):
            errs.append('spB outside dead cAcc/qAcc window')
        # 32B-rounded C-lane vector writes must stay inside their table
        for nm in ['cOff', 'cMy', 'cTot', 'qOff', 'qMy', 'qTot', 'cAcc', 'qAcc', 'hrow']:
            for Cc in (1600, 1024, 576, 256, 144, 64):
                wr = ((Cc * 4 + 31) // 32) * 32
                if T[nm][0] + wr > T[nm][0] + T[nm][1]:
                    errs.append('%s 32B-rounded write of C=%d (%dB) exceeds %dB'
                                % (nm, Cc, wr, T[nm][1]))
    print('%-8s DD=%d %-6s ubEnd=%d (<=192512 %s)  ccap=%d pcapZ=%d nmax=%d spcap=%d  %s'
          % (label, DD, ver, ubEnd, 'OK' if ubEnd <= 192512 else 'FAIL',
             ccap, pcapZ, nmax, spcap, 'CLEAN' if not errs else 'ERRORS'))
    for e in errs:
        print('        !!', e)
    return T, errs


print('=== layout self-check (both packages) ===')
for DD in (2, 3):
    for ver in ('v2136', 'v2180'):
        check(DD, ver, 'csr')

print()
print('=== DD==3 (c5) must be BIT-IDENTICAL v2136 -> v2180 ===')
a, _ = layout(3, 'v2136'), None
b, _ = layout(3, 'v2180'), None
Ta, _, _, _, _, _, _ = layout(3, 'v2136')
Tb, _, _, _, _, _, _ = layout(3, 'v2180')
diff = [k for k in Ta if k != '_meta' and Ta[k] != Tb[k]]
print('  differing tensors:', diff if diff else 'NONE  -> DD==3 UB layout unchanged')
print('  ubEnd: %d -> %d' % (Ta['_meta'][0], Tb['_meta'][0]))

print()
print('=== DD==2 v2180 key numbers vs static_asserts in source ===')
T, ccap, pcap, pcapZ, ubEnd, nmax, spcap = layout(2, 'v2180')
exp = {'ppx': 57888, 'ppj': 98848, 'hits': 148512, 'halves': 171040,
       'row32': 174112, 'ubEnd': 190496}
got = {'ppx': T['ppx'][0], 'ppj': T['ppj'][0], 'hits': T['hits'][0],
       'halves': T['halves'][0], 'row32': T['row32'][0], 'ubEnd': ubEnd}
for k in exp:
    print('  %-7s exp=%-7d got=%-7d %s' % (k, exp[k], got[k], 'OK' if exp[k] == got[k] else 'MISMATCH'))
print('  ppz end == oPJ :', T['ppz'][0] + T['ppz'][1] == T['ppj'][0], '(poison overflow lands in ppj)')
print('  hblk end == oPZ:', T['hblk'][0] + T['hblk'][1] == T['ppz'][0])
print('  halves end==row32:', T['halves'][0] + T['halves'][1] == T['row32'][0])
print('  row32 end == spA :', T['row32'][0] + T['row32'][1] == T['spA'][0])
print('  ccap >= 1601     :', ccap >= 1601)
print('  margin to 192512 :', 192512 - ubEnd)
