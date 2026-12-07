"""v2607-c6qtile UB 布局复算（逐行照抄 radius.cpp L1408-1454 的算术）。

不变量：`wEnd <= 188*1024` 必须成立，否则整个快臂 `return false`（静默丢弃，
`v2600-c6cells` 就是在 910B2 上这样整块回退的）。
"""


def layout(n, kk, fp16=False, DD=2):
    NB = 2048
    NBu = NB
    nwtot = DD * NB // 32
    cur = 0
    cur = (cur + (2 * nwtot * 4 + 63)) & ~63          # oMKP
    cur = (cur + (NBu * 4 + 63)) & ~63                 # oIX
    cur = (cur + (NBu * DD * 4 + 63)) & ~63            # oRAW
    cur = (cur + ((NBu * DD * 2 if fp16 else 0) + 63)) & ~63   # oRAWH
    cur = (cur + (NBu * 4 + 63)) & ~63                 # oC0
    cur = (cur + (NBu * 4 + 63)) & ~63                 # oC1
    cur = (cur + ((NBu * 2 if fp16 else 0) + 63)) & ~63  # oC0H
    cur = (cur + ((NBu * 2 if fp16 else 0) + 63)) & ~63  # oC1H
    nblkG = (n + NB - 1) // NB
    qt4 = 4 if nblkG == 1 else 2
    alMx = ((min(n, NB) + 63) // 64) * 64
    tbSl = 2 * NBu
    if qt4 == 4 and 4 * alMx > tbSl:
        tbSl = 4 * alMx
    tbMk = max(tbSl >> 3, 0) + 8
    if tbMk < 576:
        tbMk = 576
    cur = (cur + (tbSl * 4 + 63)) & ~63                # oD2B
    cur = (cur + (tbSl * 4 + 63)) & ~63                # oTTB
    cur = (cur + (tbSl * 4 + 63)) & ~63                # oSEL
    cur = (cur + (tbMk + 63)) & ~63                    # oMK4
    cur = (cur + (32 * 4 + 63)) & ~63                  # oQY0
    cur = (cur + (32 * 4 + 63)) & ~63                  # oQY1
    cur = (cur + ((384 if qt4 == 4 else 0) + 63)) & ~63  # oYIW
    ubEnd = cur

    WSLOT4 = 2048
    nblk = (n + NB - 1) // NB
    PST = 32 * nblk
    MST = ((4 * nblk + 31) & ~31)
    SEQB = 2 * PST * 4
    tailCap = 188 * 1024 - 2 * WSLOT4 * 8 - ubEnd
    if tailCap <= SEQB + 4 * (PST * 4 + MST):
        return None
    perQ = PST * 4 + MST
    pcq = (tailCap - SEQB) // perQ
    qchunk = min(32, 2048 // kk)
    qchunk = min(qchunk, pcq)
    oSEQ = (ubEnd + 63) & ~63
    oJM = (oSEQ + SEQB + 63) & ~63
    oPOOL = (oJM + qchunk * MST + 63) & ~63
    oW0 = (oPOOL + qchunk * PST * 4 + 63) & ~63
    oW1 = oW0 + WSLOT4 * 8
    wEnd = oW1 + WSLOT4 * 8
    return dict(n=n, kk=kk, fp16=fp16, qt4=qt4, alMx=alMx, tbSl=tbSl, tbMk=tbMk,
                ubEnd=ubEnd, qchunk=qchunk, pcq=pcq, tailCap=tailCap,
                oSEQ=oSEQ, oJM=oJM, oPOOL=oPOOL, oW0=oW0, oW1=oW1, wEnd=wEnd,
                ok=wEnd <= 188 * 1024, spare=188 * 1024 - wEnd)


for args in ((1960, 32), (2048, 32), (1536, 16), (4096, 32), (8192, 32), (1960, 32, True)):
    r = layout(*args)
    if r is None:
        print(args, '-> tail 不足，return false')
        continue
    print('n=%-5d kk=%-3d fp16=%-5s qt4=%d alMx=%-5d tbSl=%-5d tbMk=%-4d ubEnd=%-6d '
          'qchunk=%-3d wEnd=%-6d ok=%s spare=%d'
          % (r['n'], r['kk'], r['fp16'], r['qt4'], r['alMx'], r['tbSl'], r['tbMk'],
             r['ubEnd'], r['qchunk'], r['wEnd'], r['ok'], r['spare']))
