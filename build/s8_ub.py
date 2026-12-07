# -*- coding: utf-8 -*-
"""s8 · `RadiusSmallDirect` 的 S（查询级交错路数）4 -> 8 UB/mOff 可行性算术。

只读冻结文件，不写任何 ops/。模型与 `ops/radius/v2354-ubal/op_kernel/radius.cpp`
L2372-2467 的运行时 `cur` 布局逐式同构；先用 v2354 的 `uEnd` 三个已知值做自校验。

跑法：
    python -X utf8 -B build/s8_ub.py            # 校验 + 逐格表
    python -X utf8 -B build/s8_ub.py --sweep    # 每格 S=1..16 全扫
"""
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

UB_LINE = 188 * 1024          # v2354 L2434/2435 的硬线（192 512 B）
YN = 384
NBB_OLD = 4096                # v2354 的批缓冲 lane 上限（d2/tt/掩码）


def c64(x):
    return (x + 63) & ~63


def c256(x):
    return (x + 255) & ~255


def c32(x):
    return (x + 31) & ~31


def lay_old(n, DD, fp16, k, nq):
    """v2354-ubal 的布局（S 由 `Tb = min(4, NBB/as)` 决定；tlm = min(nq,Tb)*as）。"""
    al = c64(n)
    as_ = c256(al)
    tu = nq * ((k + 7) & ~7)
    Tb = (NBB_OLD // as_) if (NBB_OLD // as_) < 4 else 4
    tl = min(nq, Tb) * as_
    szAl, szTlm = c32(al * 4), c32(tl * 4)
    szTu4, szTu8 = c32(tu * 4), c32(tu * 8)
    szRaw = c32(al * DD * 4)
    szRawH = c32(al * DD * 2)
    szCQ = c32(2 * tu * 4)
    szIx = max(szAl, szCQ) if DD == 3 else max(1024, szCQ)
    cur = 512
    cur += 2 * szAl + (szAl if DD == 3 else 0)
    cur += 2 * szTlm
    cur += szIx
    cur += szAl                     # ixf
    cur += szRaw
    if fp16:
        cur += max(szRawH, YN * 4)
    cur += 3 * szTu4                # o0i / o1i / pk32b
    cur += 2 * szTu8                # o0l / o1l
    cur += 128 + szTu4 + 1536       # mkp / pk32 / oYDC
    return cur, Tb, tl


def lay_new(n, DD, fp16, k, nq, S):
    """S 路布局：mk8 = ceil32(Sb*as/8) B，d2/tt = Sb*as*4 B；Sb = min(S, nq, UB, 255rpt)。"""
    al = c64(n)
    as_ = c256(al)
    tu = nq * ((k + 7) & ~7)
    szAl, szTu4, szTu8 = c32(al * 4), c32(tu * 4), c32(tu * 8)
    szRaw = c32(al * DD * 4)
    szRawH = c32(al * DD * 2)
    szCQ = c32(2 * tu * 4)
    szIx = max(szAl, szCQ) if DD == 3 else max(1024, szCQ)
    szFix = (2 * szAl + (szAl if DD == 3 else 0) + szIx + szAl + szRaw +
             (max(szRawH, YN * 4) if fp16 else 0) +
             3 * szTu4 + 2 * szTu8 + 128 + szTu4 + 1536)
    per = 8 * as_ + as_ // 8          # 2*as*4 (d2+tt) + as/8 (掩码) 每个 slot
    sb = min(S, nq, (UB_LINE - szFix) // per if szFix < UB_LINE else 1,
             16320 // as_ if 16320 // as_ > 0 else 1)
    sb = max(sb, 1)
    tl = sb * as_
    mk = c32(tl // 8)
    cur = mk + szFix + 2 * c32(tl * 4)
    return cur, sb, tl, szFix, per


def envelope(S=8):
    """联合包络：al ∈ 256..2048（步 256）× tu ∈ 8..1024（步 8，超集）× DD × fp16 的最大 uEnd。"""
    best = (0, None)
    for DD in (2, 3):
        for fp16 in (False, True):
            for al in range(256, 2049, 256):
                as_ = c256(al)
                for tu in range(8, 1025, 8):
                    szAl, szTu4, szTu8 = c32(al * 4), c32(tu * 4), c32(tu * 8)
                    szRaw = c32(al * DD * 4)
                    szRawH = c32(al * DD * 2)
                    szCQ = c32(2 * tu * 4)
                    szIx = max(szAl, szCQ) if DD == 3 else max(1024, szCQ)
                    szFix = (2 * szAl + (szAl if DD == 3 else 0) + szIx + szAl + szRaw +
                             (max(szRawH, YN * 4) if fp16 else 0) +
                             3 * szTu4 + 2 * szTu8 + 128 + szTu4 + 1536)
                    per = 8 * as_ + as_ // 8
                    sb = min(S, (UB_LINE - szFix) // per if szFix < UB_LINE else 1,
                             16320 // as_ if 16320 // as_ > 0 else 1)
                    sb = max(sb, 1)
                    e = szFix + sb * per
                    if e > best[0]:
                        best = (e, (al, tu, DD, fp16, sb))
    return best


def row(tag, n, DD, fp16, k, nq, note=''):
    o_end, o_tb, o_tl = lay_old(n, DD, fp16, k, nq)
    n_end, sb, tl, fix, per = lay_new(n, DD, fp16, k, nq, 8)
    print('%-10s n=%-5d D=%d %-4s k=%-2d nq=%-2d | old uEnd=%7d Tb=%d tl=%5d | '
          'new uEnd=%7d Sb=%d tl=%5d | room=%6d per=%5d | %s'
          % (tag, n, DD, 'fp16' if fp16 else 'fp32', k, nq, o_end, o_tb, o_tl,
             n_end, sb, tl, UB_LINE - fix, per, note))
    return o_end, n_end, sb


def main():
    print('=' * 132)
    print('[1] 模型自校验：v2354 NOTES 的三个已知 uEnd（c1@2048 104576 / c7@1024 74880 / c8@2048 85632(nq=2)）')
    print('=' * 132)
    chk = [('c1@2048', 2048, 3, False, 32, 4, 104576),
           ('c7@1024', 1024, 3, True, 8, 4, 74880),
           ('c8@2048', 2048, 2, True, 8, 2, 85632)]
    okall = True
    for tag, n, DD, f, k, nq, want in chk:
        got, tb, tl = lay_old(n, DD, f, k, nq)
        ok = got == want
        okall &= ok
        print('  %-9s model=%7d  NOTES=%7d  %s (Tb=%d tl=%d)' % (tag, got, want, 'OK' if ok else '**MISMATCH**', tb, tl))
    print('  模型自校验: %s' % ('PASS' if okall else 'FAIL'))

    print()
    print('=' * 132)
    print('[1b] S=8 联合包络（al×tu×DD×fp16 全扫，Sb 由 uLine 反算）')
    print('=' * 132)
    e, w = envelope(8)
    print('  最大 uEnd = %d B（al=%d, tu=%d, DD=%d, fp16=%s, Sb=%d）  余量 = %d B'
          % ((e,) + w[:4] + (w[4], UB_LINE - e)))
    # 静态下限：Sb=1 也必须放得下（代码里的 static_assert 用的就是这条）
    worst_fix = 0
    for DD in (2, 3):
        for fp16 in (False, True):
            al = 2048
            tu = 1024
            szAl, szTu4, szTu8 = c32(al * 4), c32(tu * 4), c32(tu * 8)
            szRaw, szRawH = c32(al * DD * 4), c32(al * DD * 2)
            szCQ = c32(2 * tu * 4)
            szIx = max(szAl, szCQ) if DD == 3 else max(1024, szCQ)
            szFix = (2 * szAl + (szAl if DD == 3 else 0) + szIx + szAl + szRaw +
                     (max(szRawH, YN * 4) if fp16 else 0) +
                     3 * szTu4 + 2 * szTu8 + 128 + szTu4 + 1536)
            worst_fix = max(worst_fix, szFix)
    print('  CAP_FIX（al=2048/tu=1024 的"其余一切"上界）= %d B；加 Sb=1 的 1 个 slot(%d B) = %d B ≤ %d ✓'
          % (worst_fix, 8 * 2048 + 256, worst_fix + 8 * 2048 + 256, UB_LINE))

    print()
    print('=' * 132)
    print('[2] 判题四格（nq 取自 v2357-nq7 NOTES：c1 m=75/bn=19=>4, c7 m=77/bn=20=>4, c8 m=43/bn=20=>3；c2 不进本函数）')
    print('=' * 132)
    row('c1@1024', 1024, 3, False, 32, 4, '当前形状')
    row('c1@2048', 2048, 3, False, 32, 4, '任务书形状')
    row('c7@1024', 1024, 3, True, 8, 4, '当前形状')
    row('c8@2048', 2048, 2, True, 8, 3, '当前形状(n 未测)')
    row('c2@4096', 4096, 2, False, 64, 3, '入口 n>2048 拒绝 => 永不到此')
    print()
    print('  同一批形状，假设 host 把 B 压到 nq=7 / nq=10（v2357 §4.2 的下一档）：')
    row('c1 nq=7', 1024, 3, False, 32, 7, '')
    row('c1 nq=10', 1024, 3, False, 32, 10, '')
    row('c7 nq=7', 1024, 3, True, 8, 7, '')
    row('c8 nq=10', 2048, 2, True, 8, 10, '')
    print()
    print('  mOff 判据：mk8 新尺寸 = ceil32(Sb*as/8) B = Sb*al/32 字（as/32 整字，as%256==0）;')
    print('  最大读地址 = ((Sb-1)*as + al)/32 字 = Sb*as/32 字（al==as 时取等）= szMK/4 => 恒不越界。')

    print()
    print('=' * 132)
    print('[4] 两种"能上几路"的口径对照（任务书要求按 v2354 的 `S_max` 公式报一行一格）')
    print('=' * 132)
    print('  v2354 口径：`S_max = 1 + floor((188K - uEnd) / (al*4))`（每条额外链 = 再复制一份点平面，4 B/lane）')
    print('  本包口径  ：每多一路 = `perSlot = 8*as + as/8` B（d2 + tt + 掩码），`Sb = min(8, nq, 16320/as, room/perSlot)`')
    print()
    print('  %-9s %-8s | %-28s | %-34s' % ('格', 'nq', 'v2354 的 S_max 公式（老布局）', '本包实测 Sb（新布局；uEnd）'))
    print('  ' + '-' * 118)
    for tag, n, DD, fp16, k, nq in [('c1', 1024, 3, False, 32, 4), ('c1', 2048, 3, False, 32, 4),
                                    ('c7', 1024, 3, True, 8, 4), ('c8', 1024, 2, True, 8, 3),
                                    ('c8', 2048, 2, True, 8, 3), ('c2', 2048, 2, False, 8, 3)]:
        o_end, _, _ = lay_old(n, DD, fp16, k, nq)
        n_end, sb, tl, _, _ = lay_new(n, DD, fp16, k, nq, 8)
        v = 1 + (UB_LINE - o_end) // (c64(n) * 4)
        print('  %-9s %-8d | S_max=%-3d (uEnd=%7d)      | Sb=%-2d  (uEnd=%7d, tl=%5d)'
              % ('%s@%d' % (tag, n), nq, v, o_end, sb, n_end, tl))
    print('  ⚠️ 两个口径不同源：v2354 那条按"复制点平面"算，本包按"加宽批"算（不复制点平面，只加 d2/tt/掩码）。')
    print('     c2 的 `n` 至今未测（§0.3 只有 c4/c5/c6 的 n 分箱）；`n > 2048` 时入口闸 L2330 直接拒 ⇒ 与本包无关。')

    if '--sweep' in sys.argv:
        print()
        print('=' * 132)
        print('[3] 每格 S=1..16 全扫（uEnd / 实际 Sb；`=` 表示 S 被 UB 或 255-repeat 或 nq 压回）')
        print('=' * 132)
        cells = [('c1@1024', 1024, 3, False, 32, 4), ('c1@2048', 2048, 3, False, 32, 4),
                 ('c7@1024', 1024, 3, True, 8, 4), ('c8@2048', 2048, 2, True, 8, 3),
                 ('nq=8 D3 n1024 f16', 1024, 3, True, 8, 8),
                 ('nq=10 D3 n1024 f32', 1024, 3, False, 32, 10),
                 ('nq=16 D2 n2048 f16', 2048, 2, True, 8, 16)]
        for tag, n, DD, f, k, nq in cells:
            line = '  %-20s nq=%-2d  ' % (tag, nq)
            for S in range(1, 17):
                e, sb, tl, _, _ = lay_new(n, DD, f, k, nq, S)
                mark = '%d%s' % (e, '=' if sb != S else '')
                line += '%-7s' % mark
            print(line)
        print('  （"100000=" 表示要 S=4 才放得下；"16384=" 表示 S=8 被压到 4）')


if __name__ == '__main__':
    main()
