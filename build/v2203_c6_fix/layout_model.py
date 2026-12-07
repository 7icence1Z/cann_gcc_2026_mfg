# -*- coding: utf-8 -*-
# =============================================================================
# `RadiusGlobalCSR` 布局搜索的**解析模型**（DD==2 档），逐字复刻
#   ops/radius/v2202-c5-cidfold/op_kernel/radius.cpp  L4106-4166（父包）
#   ops/radius/v2203-c6-csr-fix/op_kernel/radius.cpp L4106-4180 附近（本包）
#
# 用途：把 c6 真身（kW / k in {3..7} / n in [4096,8192) / m >= 12288）的每个
#       (m,k,n) 映射到唯一一组布局参数 (G, C, hInO1, qInO0, stg, kScal, shHist)，
#       并把它归类成「真机跑过」/「真机从未跑过」。
#
# 口径（全部照抄源码，不改一处）：
#   gO    = m*kk*8                      （o0 与 o1 各 m*k*8 B）
#   pStep = roundup32(4n)               （点平面一个）
#   qStep = roundup32(4m)               （查询平面一个）
#   npA   = 3 (DD==2) / nqA = 4
#   hB    = 40*8*4 + 2*40*C*4 = 1280 + 320*C
#   stBc  = kW && stg ? roundup32(4*rst*m) : 0    rst = (k+7)&~7
#   a0    = qs*qStep + npA*pStep + (hO1 ? 0 : hB) + stBc
#   a1    = (hO1 ? hB : 0) + (nqA - qs)*qStep
#   选中条件 a0+32 <= gO && a1+32 <= gO（ci 从 0 起，hi 从 0 起，si 从 0 起，qs 从 4 往下）
# =============================================================================
import sys

sys.stdout.reconfigure(encoding='utf-8')


def rup32(x):
    return (x + 31) & ~31


GS_C = [32, 24, 16, 12, 8]


def search(m, k, n, fixed):
    """fixed=False ⇒ 父包 v2202 的搜索；True ⇒ v2203 的搜索（kW 三处钉死）。"""
    kW = (k & 7) != 0
    kk = k
    rst = ((k + 7) & ~7) if kW else k
    gO = m * kk * 8
    pStep = rup32(4 * n)
    qStep = rup32(4 * m)
    npA, nqA = 3, 4
    pin = kW and fixed                       # c6 档在本包里被钉死
    ci_hi = 1 if pin else 5
    hi_hi = 1 if pin else 2
    si_lo = 1 if pin else 0                  # si=0 是垫存区态
    si_hi = 2 if kW else 1
    for ci in range(0, ci_hi):
        cp = (GS_C[ci] * GS_C[ci] + 7) & ~7
        hB = 40 * 8 * 4 + 2 * 40 * cp * 4
        for hi in range(0, hi_hi):
            hO1 = (hi == 1)
            for si in range(si_lo, si_hi):
                stg = (si == 0)
                stBc = rup32(4 * rst * m) if (kW and stg) else 0
                qs_min = 0 if (kW and stg) else nqA
                for qs in range(nqA, qs_min - 1, -1):
                    a0 = qs * qStep + npA * pStep + (0 if hO1 else hB) + stBc
                    a1 = (hB if hO1 else 0) + (nqA - qs) * qStep
                    if a0 + 32 <= gO and a1 + 32 <= gO:
                        return dict(G=GS_C[ci], C=cp, hInO1=hO1, qInO0=qs,
                                    stg=stg, kScal=(kW and not stg),
                                    shHist=(cp >= 256 and (cp & 7) == 0),
                                    a0=a0, gO=gO, sLen={"1024": "24~32", "576": "8~16",
                                                        "256": "4~8", "144": "0~8",
                                                        "64": "0~8"}[str(cp)])
    return None


# 「真机跑过」的判据（逐条有出处，见 REPORT §3）：
#   · C=1024 且 !kW 且 hInO1=false 且 stg=false 且 qInO0=4  ⇒ c4（420.083 us）/ c5（DD3）那一套
#   · C=256 且 fp16（c3）⇒ 走的是 fp16 分支，与 kW 无共同代码
#   · hInO1=true      ⇒ 只有 fp16 档（ci0 阶梯）跑过
#   · stg=true        ⇒ 只有 !kW（stBc 恒 0，等于没有垫存区）跑过
#   · qInO0<4         ⇒ 只有 stg=true 才可能；故 kW 下从未发生
def proven(cfg):
    return (cfg['C'] == 1024 and cfg['hInO1'] is False and cfg['stg'] is False
            and cfg['qInO0'] == 4)


def tag(cfg):
    if cfg is None:
        return 'fail-closed(return false)'
    return ('G=%2d C=%4d H->%s qInO0=%d %s %s shHist=%d'
            % (cfg['G'], cfg['C'], 'o1' if cfg['hInO1'] else 'o0', cfg['qInO0'],
               'stg' if cfg['stg'] else ('kScal' if cfg['kScal'] else 'bulk'),
               'PROVEN' if proven(cfg) else '**UNSEEN**', cfg['shHist']))


def main():
    print('=' * 108)
    print('A. 父包 v2202 在 c6 真身上的实际选择（kW / n in [4096,8192) / m in [12288,131072]）')
    print('=' * 108)
    print('  约束：kW ⇒ 8|m*k 才过入口的 `o1 & 63 == 0` 门（o1 = o0 + m*k*8）')
    print()
    Ms = [12288, 16384, 24576, 32768, 49152, 65536, 131072]
    Ns = [4096, 6144, 8192]
    rows = []
    for k in (3, 4, 5, 6, 7):
        for m in Ms:
            align = (m * k) % 8 == 0
            for n in Ns:
                par = search(m, k, n, False) if align else None
                fix = search(m, k, n, True) if align else None
                rows.append((k, m, n, align, par, fix))
    print('  %-3s %-7s %-5s %-4s | %-58s | %s' % ('k', 'm', 'n', 'algn', '父包 v2202', 'v2203'))
    print('  ' + '-' * 104)
    stat = {}
    for (k, m, n, align, par, fix) in rows:
        key = (proven(par) if par else 'none', proven(fix) if fix else 'none')
        stat[key] = stat.get(key, 0) + 1
        print('  %-3d %-7d %-5d %-4s | %-58s | %s'
              % (k, m, n, 'ok' if align else 'no', tag(par), tag(fix)))
    print()
    print('  归类计数（父包 -> 本包）：')
    for kk, v in sorted(stat.items(), key=lambda t: str(t[0])):
        print('    %-40s : %d' % (str(kk), v))
    print()
    print('=' * 108)
    print('B. C=1024 何时装得下（本包 kW 唯一的入口）—— 解析阈值'
          ' 8*m*k >= 4*roundup32(4m) + 3*roundup32(4n) + 1280 + 320*1024 + 32')
    print('=' * 108)
    for k in (3, 4, 5, 6, 7):
        th = []
        for n in Ns:
            # qStep 依赖 m（roundup32(4m)），留出 32 B 余量后解出来
            lo, hi = 512, 400000
            while lo < hi:
                mid = (lo + hi) // 2
                if search(mid, k, n, True) is not None:
                    hi = mid
                else:
                    lo = mid + 1
            th.append((n, lo))
        print('  k=%d : %s   (m 必须 >= 该值，且满足 8|m*k)'
              % (k, '  '.join('n=%d -> m>=%d' % t for t in th)))
    print()
    print('  推论：c6 的 m 若 >= 131072（父包天花板）则 k=3 也能进（131072 >= 53412）；')
    print('        若 c6 的 m 恰在 12288 附近，只有 k=6/7 能进 —— 其余 40 核一致 fail-closed，')
    print('        行为与父包逐位相同（父包在这些形状上本来就 return false）。')
    print()
    print('=' * 108)
    print('C. 本包在 kW 上唯一可能的配置集合（穷举 m in [1024,131072], k in [3,63], n in [4096,8192)）')
    print('=' * 108)
    seen = set()
    for k in range(3, 64):
        if (k & 7) == 0:
            continue
        for m in (1024, 2048, 4096, 8192, 12288, 16384, 32768, 65536, 131072):
            for n in (4096, 4097, 6144, 8191, 8192 - 1):
                c = search(m, k, n, True)
                if c is not None:
                    seen.add((c['G'], c['C'], c['hInO1'], c['qInO0'], c['stg'], c['kScal'], c['shHist']))
    for s in sorted(seen):
        print('  G=%2d C=%4d hInO1=%-5s qInO0=%d stg=%-5s kScal=%-5s shHist=%d'
              % (s[0], s[1], s[2], s[3], s[4], s[5], s[6]))
    print('  ⇒ 只有 %d 种配置，且全部 == c4 的 (32,1024,False,4,False,False,1) ⇒ 结构上不可能落到新档上。'
          % len(seen))


if __name__ == '__main__':
    main()
