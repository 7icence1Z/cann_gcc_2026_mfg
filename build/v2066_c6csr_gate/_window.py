# -*- coding: utf-8 -*-
"""v2066 kW 档的**预登记 engage 窗口**：按内核 oTot 公式反解每档 k 的最小 m。

内核判据（`op_kernel/radius.cpp` L4518-4527）：`oTot + 32 <= m*kk*8`；
先试光环（`haloG=true`，`pSE=al(36n)`、再 +2*htB），失败则 `haloG=false`（`pSE=al(4n)`），仍失败就 `return false`。
"""
C, htB = 1024, (1361 * 4 + 31) & ~31
histB = 40 * C * 4


def al(x):
    return (x + 31) & ~31


def o_tot(n, m, k, halo):
    rst = (k + 7) & ~7
    oTB = 40 * 8 * 4 + 2 * histB + 4 * al(4 * m) + al(4 * rst * m)
    return oTB + 3 * (al(36 * n) if halo else al(4 * n)) + (2 * htB if halo else 0)


def m_min(n, k):
    """返回 (halo 档最小 m, no-halo 档最小 m)，都按 `m*kk*8 >= oTot+32` 反解后逐步精化。"""
    out = []
    for halo in (True, False):
        lo, hi = 1024, 131072
        if o_tot(n, hi, k, halo) + 32 > hi * k * 8:
            out.append(None)
            continue
        while lo < hi:
            mid = (lo + hi) // 2
            if o_tot(n, mid, k, halo) + 32 <= mid * k * 8:
                hi = mid
            else:
                lo = mid + 1
        out.append(lo if lo % 8 == 0 else (lo + 7) // 8 * 8)
    return out


for n in (4096, 8192):
    print('n = %d' % n)
    for k in (9, 10, 11, 13, 16, 17, 20, 24, 25, 28, 31):
        h, f = m_min(n, k)
        gate = min([x for x in (h, f) if x]) if (h or f) else None
        print('  k=%-3d rst=%-2d halo: m>=%-7s no-halo: m>=%-7s -> effective m>=%s'
              % (k, (k + 7) & ~7,
                 h if h else 'IMPOSSIBLE', f if f else 'IMPOSSIBLE',
                 gate if gate else 'NEVER'))
