# -*- coding: utf-8 -*-
"""v2354-ubal 的 UB 布局模型：逐格打印 RadiusSmallDirect 的偏移/实需/`uEnd`。

⚠️ 这是**模型**（与 `op_kernel/radius.cpp` L2372 起的 `cur` 布局逐式同构），不是真机读数。
   真机/门禁读数见 `NOTES.md` 的「门禁」节。
"""
import sys

OLD_UEND = 166016


def ceil(v, a):
    return (v + a - 1) // a * a


def up32(v):
    return (v + 31) // 32 * 32


def lay(n, d, fp16, k, nq):
    al = ceil(n, 64)
    as_ = ceil(al, 256)
    kk8 = ceil(k, 8)
    tu = nq * kk8
    tb = min(4, 4096 // as_)
    tlm = min(nq, tb) * as_
    szAl = up32(al * 4)
    szTlm = up32(tlm * 4)
    szTu4 = up32(tu * 4)
    szTu8 = up32(tu * 8)
    szRaw = up32(al * d * 4)
    szRawH = up32(al * d * 2)
    szCQ = up32(2 * tu * 4)
    o = {}
    o['oMK'] = 0
    cur = 512
    for nm, sz in (('oC0', szAl), ('oC1', szAl)):
        o[nm] = cur; cur += sz
    o['oC2'] = cur
    if d == 3:
        cur += szAl
    o['oD2'] = cur; cur += szTlm
    o['oTT'] = cur; cur += szTlm
    szIx = max(szAl, szCQ) if d == 3 else max(1024, szCQ)
    o['oIX'] = cur; cur += szIx
    o['oIXI'] = cur; cur += szAl
    o['oRAW'] = cur; cur += szRaw
    o['oRAWH'] = cur
    if fp16:
        cur += max(szRawH, 384 * 4)
    for nm in ('oO0I', 'oO1I', 'oPKB'):
        o[nm] = cur; cur += szTu4
    for nm in ('oO0', 'oO1'):
        o[nm] = cur; cur += szTu8
    o['oMKP'] = cur; cur += 128
    for nm in ('oPK32',):
        o[nm] = cur; cur += szTu4
    o['oYDC'] = cur; cur += 1536
    o['uEnd'] = cur
    o['_'] = dict(al=al, as_=as_, tu=tu, tlm=tlm, kk8=kk8, szIx=szIx, szRaw=szRaw)
    return o


CASES = [
    # name, n, d, fp16, k, nq, 依据
    ('c1 (任务书 n=2048)', 2048, 3, False, 32, 4, 'm=75,bn=20 => 每核 3~4'),
    ('c1 (父代理 n=1024)', 1024, 3, False, 32, 4, '同上'),
    ('c7 (n=1024/1025)', 1024, 3, True, 8, 4, 'm=75,bn=20'),
    ('c8 (n=2048 入口上限)', 2048, 2, True, 8, 2, 'm~28,bn~14'),
    ('c8 (任务书 n=4096)', 4096, 2, True, 8, 2, '被入口 n<=2048 拒'),
    ('c2 (n=4096)', 4096, 2, False, 8, 2, 'segA=false + n>2048 拒'),
]

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    for nm, n, d, f16, k, nq, why in CASES:
        o = lay(n, d, f16, k, nq)
        x = o['_']
        print('%-24s n=%-5d D=%d %s k=%-2d nq=%d | al=%d as=%d tu=%d tlm=%d | uEnd=%6d  freed=%6d  (%.1f%%) | %s'
              % (nm, n, d, 'fp16' if f16 else 'fp32', k, nq, x['al'], x['as_'], x['tu'], x['tlm'],
                 o['uEnd'], OLD_UEND - o['uEnd'], 100.0 * (OLD_UEND - o['uEnd']) / OLD_UEND, why))
    o = lay(2048, 3, True, 64, 16)
    print('worst-case (n=2048,D=3,fp16,tu=1024,tlm=4096): uEnd=%d (static_assert uCap 145536)' % o['uEnd'])
