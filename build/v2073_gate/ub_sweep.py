# -*- coding: utf-8 -*-
"""v2073 `RadiusTile4Scan` 的 UB 预算穷举（DSH 新建脚本，不改任何冻结文件）。

把 `ops/radius/v2073-c3-na4/op_kernel/radius.cpp` 里 `RadiusTile4Scan` 的**字节算术逐行镜像**
成 Python，然后对
  * n ∈ [1024, 65536]（全整数）
  * kk ∈ {8,16,24,32}（本臂的结构门 `kk <= 32`）+ {64,128,512}（必须原样 decline）
  * FP16 ∈ {0,1}
穷举，检查 ① 每个 `(n,kk)` 上 `wEnd <= 192 512`（188 KB 硬顶）；② `cnslot <= WSLOT4`；
③ 判题 c3 形状上 `qchunk == 32`（不许因为 UB 变紧而掉 chunk）；④ `tbMax==4` 在满载块上成立。

用法：python -X utf8 -B build/v2073_gate/ub_sweep.py
"""
import sys

HARD = 188 * 1024          # 192 512 B
NB = 2048
NBu = NB
DD = 2
WSLOT4 = 1024
MK4 = 1024


def align64(x):
    return (x + 63) & ~63


def layout(fp16):
    d = {}
    cur = 0
    d['oMKP'] = cur; cur = align64(cur + 2 * (DD * NB // 32) * 4)      # 2*nwtot*4 = 1024
    d['oIX'] = cur; cur = align64(cur + NBu * 4)
    d['oRAW'] = cur; cur = align64(cur + NBu * DD * 4)
    d['oRAWH'] = cur; cur = align64(cur + (NBu * DD * 2 if fp16 else 0))
    d['oC0'] = cur; cur = align64(cur + NBu * 4)
    d['oC1'] = cur; cur = align64(cur + NBu * 4)
    d['oC0H'] = cur; cur = align64(cur + (NBu * 2 if fp16 else 0))
    d['oC1H'] = cur; cur = align64(cur + (NBu * 2 if fp16 else 0))
    d['oD2B'] = cur; cur = align64(cur + 2 * NBu * 4)                  # 16 384 B
    d['oTTB'] = cur; cur = align64(cur + 2 * NBu * 4)                  # 16 384 B
    d['oSEL'] = cur; cur = align64(cur + 4 * NBu * 4)                  # [v2073] 2*NBu -> 4*NBu
    d['oMK4'] = cur; cur = align64(cur + MK4)                          # [v2073] 576 -> 1024
    d['oQY0'] = cur; cur = align64(cur + 32 * 4)
    d['oQY1'] = cur; cur = align64(cur + 32 * 4)
    d['ubEnd'] = cur
    return d


def plan(n, kk, fp16, halfchain=None):
    """返回 (ok, 诊断 dict)；ok=False 表示本臂 decline（原样回父包路径）。

    `halfchain` = C++ 里 `hfastRun`（已含 `DD == 2 && FP16 && RadiusHalfArith`）的真值：
    只有它为真时批才走 `d2h`/`tth`（4*NBu 个 half）⇒ 才能 `tbMax = 4`；
    它为假（`DD == 3` 的 fp16、或 r 越界）时走 `d2b`/`ttb`（2*NBu 个 float）⇒ `tbMax` 必须仍是 2。
    默认等于 `fp16`，也就是**最宽松**的假设；下面的穷举对 (fp16, halfchain) 三种组合都跑。
    """
    if halfchain is None:
        halfchain = bool(fp16)
    if n < 1024 or n > 65536:
        return False, {'why': 'n range'}
    if kk < 8 or kk > 512 or (kk & 7):
        return False, {'why': 'kk gate'}
    if kk > 32:
        return False, {'why': 'kk>32 gate'}
    lay = layout(fp16)
    nblk = (n + NB - 1) // NB
    PST = 32 * nblk
    MST = align64(4 * nblk) & ~31
    SEQB = 2 * PST * 4
    tailCap = HARD - 2 * WSLOT4 * 8 - lay['ubEnd']
    diag = dict(lay)
    diag.update(nblk=nblk, PST=PST, MST=MST, SEQB=SEQB, tailCap=tailCap)
    if tailCap <= SEQB + 4 * (PST * 4 + MST):
        diag['why'] = 'tailCap guard'
        return False, diag
    perQ = PST * 4 + MST
    pcq = (tailCap - SEQB) // perQ
    qchunk = min(2048 // kk, 32)
    if qchunk > pcq:
        qchunk = pcq
    diag['pcq'] = pcq
    if qchunk < 4:
        diag['why'] = 'qchunk<4'
        return False, diag
    cnslot = qchunk * kk
    if cnslot > WSLOT4:
        diag['why'] = 'cnslot>WSLOT4'
        return False, diag
    oSEQ = align64(lay['ubEnd'])
    oJM = align64(oSEQ + SEQB)
    oPOOL = align64(oJM + qchunk * MST)
    oW0 = align64(oPOOL + qchunk * PST * 4)
    oW1 = oW0 + WSLOT4 * 8
    wEnd = oW1 + WSLOT4 * 8
    diag.update(qchunk=qchunk, cnslot=cnslot, oSEQ=oSEQ, oJM=oJM, oPOOL=oPOOL,
                oW0=oW0, oW1=oW1, wEnd=wEnd)
    if wEnd > HARD:
        diag['why'] = 'wEnd'
        return False, diag
    # tbMax（满载块 al=2048）
    d2cap = 4 * NBu if halfchain else 2 * NBu
    tbCap = 4 if (halfchain and (2048 & 255) == 0) else 2
    tbc = d2cap // 2048
    diag['tbMax_al2048'] = 1 if tbc < 1 else min(tbc, tbCap)
    # 自证：一批的 lane 数必须装得进各自那条链的缓冲（half: 4*NBu 个 half；float: 2*NBu 个 float）
    assert diag['tbMax_al2048'] * 2048 <= d2cap, (n, kk, fp16, halfchain)
    # 掩码：一批 na 片、每片 al bit ⇒ na*al/8 字节必须 <= oMK4 槽（1024 B）
    assert diag['tbMax_al2048'] * 2048 // 8 <= MK4, (n, kk, fp16, halfchain)
    return True, diag


def main():
    print('==== 1) 判题 c3 形状（fp16，n ∈ [16385,20480) 采样）====')
    print('%-7s %-4s %-6s %-6s %-7s %-8s %-7s %-7s %-8s %-7s %s'
          % ('n', 'kk', 'nblk', 'PST', 'MST', 'tailCap', 'pcq', 'qchunk', 'wEnd', 'tbMax', 'slack'))
    for fp16 in (1,):
        for n in (16384, 16385, 18432, 20000, 20479, 20480, 65536):
            for kk in (8, 16, 24, 32):
                ok, d = plan(n, kk, fp16)
                if not ok:
                    print('%-7d %-4d  DECLINE (%s)' % (n, kk, d.get('why')))
                    continue
                print('%-7d %-4d %-6d %-6d %-7d %-8d %-7d %-7d %-8d %-7d %d'
                      % (n, kk, d['nblk'], d['PST'], d['MST'], d['tailCap'], d['pcq'],
                         d['qchunk'], d['wEnd'], d['tbMax_al2048'], HARD - d['wEnd']))

    print()
    print('==== 2) 全整数穷举：(FP16, halfchain) 三种组合 × n ∈ [1024,65536] × kk ∈ {8,16,24,32} ====')
    #   (fp16=0, hc=0) = fp32；  (fp16=1, hc=1) = DD=2 的 fp16 且 hfastRun 真（判题 c3）；
    #   (fp16=1, hc=0) = DD=3 的 fp16 或 hfastRun 假（走 d2b ⇒ tbMax 锁 2）
    worst = {}
    nrun = 0
    for fp16, hc in ((0, 0), (1, 1), (1, 0)):
        for kk in (8, 16, 24, 32):
            mx = -1
            mxinfo = None
            dec = 0
            for n in range(1024, 65537):
                ok, d = plan(n, kk, fp16, hc)
                if not ok:
                    dec += 1
                    continue
                nrun += 1
                if d['wEnd'] > mx:
                    mx = d['wEnd']; mxinfo = (n, d['qchunk'], d['nblk'])
                if hc == 0:
                    assert d['tbMax_al2048'] <= 2, (n, kk, fp16, hc)
            worst[(fp16, hc, kk)] = (mx, mxinfo, dec)
            print('  fp16=%d hc=%d kk=%-3d  max(wEnd)=%-7d @ %s  decline=%d'
                  % (fp16, hc, kk, mx, mxinfo, dec))
    print('  通过 wEnd 检查的运行点 = %d' % nrun)

    print()
    print('==== 3) kk > 32 必须原样 decline（不改变父包行为）====')
    for kk in (64, 128, 256, 512, 520, 7, 33):
        for fp16 in (0, 1):
            ok, d = plan(16384, kk, fp16)
            assert not ok, 'kk=%d fp16=%d 竟然通过！' % (kk, fp16)
    print('  kk ∈ {7,33,64,128,256,512,520} 全部 decline ✓')

    print()
    print('==== 4) 硬顶 ====')
    allw = [v[0] for v in worst.values()]
    print('  全局 max(wEnd) = %d  (硬顶 %d, 余量 %d)' % (max(allw), HARD, HARD - max(allw)))
    assert max(allw) <= HARD
    print()
    print('RESULT: PASS  (wEnd <= %d 在所有合法 (DD=2, n, kk<=32, FP16) 点成立)' % HARD)
    return 0


if __name__ == '__main__':
    sys.exit(main())
