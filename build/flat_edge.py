# -*- coding: utf-8 -*-
"""v2277-flat-idx 边界用例：查询坐标**恰好落在**归核/归子格边界上（X0/Y0/cx1/cy1）。

做法
----
* 点云取整数格点：x 步 12.5 覆盖 [0,800]、y 步 32 覆盖 [0,800]；再在每个 bbox 采样窗里
  钉 3 个极值 ⇒ `mnx=mny=0`、`mxx=mxy=800` ⇒ `cw=100`、`rh=800*0.2f`、`sw=12.5`、`sh=rh*0.2f`。
* 查询取「核边界 100*col」「子格 x 边界 X0+12.5*scx」「行边界 Y0+rh*rw」「子格 y 边界
  Y0+sh*scy」的**精确浮点值**，每个还带上 ±1 ulp 两个邻值（防编译器 FMA 收缩差 1 ulp 而错过平局）。
* 对照 = 朴素全扫 golden（`tools/radius_ref.py`）。

`--power` 会把两条 `CMPMODE::LT` 改成 `LE`（子格/归核回到**双闭**区间）另编一发 exe，
证明这个用例对「边界点被两方重复认领」确实有检出力；跑完立刻把源文件按原字节写回并校验 md5。
"""
import io
import os
import sys

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2277-flat-idx'
P = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_edge')
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS          # noqa: E402
import ab2dt as ab              # noqa: E402

RS.OUTD = ISO

F = np.float32
N = 8192
M = 1024
K = 64
R = 6.0


def make_pts(n):
    """整数格点 + 每个 bbox 采样窗钉极值，保证 bbox 恰好是 [0,800]^2。"""
    xs = np.arange(65, dtype=np.float32) * F(12.5)      # 0 .. 800
    ys = np.arange(26, dtype=np.float32) * F(32.0)      # 0 .. 800
    i = np.arange(n)
    g = np.empty((n, 2), np.float32)
    g[:, 0] = xs[i % 65]
    g[:, 1] = ys[(i // 65) % 26]
    for b8 in range(8):
        st = ((n * b8) // 8) & ~15
        if st + 16 > n:
            st = max(0, n - 16)
        g[st] = (0.0, 0.0)
        g[st + 1] = (800.0, 800.0)
        g[st + 15] = (0.0, 800.0)
    return g


def nbrs(v):
    """v 本身 + 两侧各 1 ulp（显式 float32，避免被提升成 float64）。"""
    v = F(v)
    return [F(np.nextafter(v, F(-3.0e38))), v, F(np.nextafter(v, F(3.0e38)))]


def bounds():
    """复刻 kernel L5757-5772 / L5884-5887 的 fp32 边界算式。"""
    mnx, mny = F(0.0), F(0.0)
    spx, spy = F(800.0), F(800.0)
    cw = F(spx * F(0.125))
    if not (cw > F(R)):
        cw = F(R)
    rh = F(spy * F(0.2))
    if not (rh > F(R)):
        rh = F(R)
    sw, sh = F(cw * F(0.125)), F(rh * F(0.2))
    X0 = [F(mnx + F(cw * F(col))) for col in range(8)]
    Y0 = [F(mny + F(rh * F(rw))) for rw in range(5)]
    return cw, rh, sw, sh, X0, Y0


def make_q(m):
    cw, rh, sw, sh, X0, Y0 = bounds()
    # x：核边界（col>=1 的 X0）、子格边界 X0+sw*scx（scx=1..7），各带 ±1ulp
    xs = []
    for col in range(1, 8):
        xs += nbrs(X0[col])
    for col in range(8):
        for scx in range(1, 8):
            xs += nbrs(F(X0[col] + F(sw * F(scx))))
    # y：行边界 Y0(rw>=1)、子格边界 Y0+sh*scy（scy=1..4），各带 ±1ulp
    ys = []
    for rw in range(1, 5):
        ys += nbrs(Y0[rw])
    for rw in range(5):
        for scy in range(1, 5):
            ys += nbrs(F(Y0[rw] + F(sh * F(scy))))
    xs = np.array(sorted(set(float(v) for v in xs)), dtype=np.float32)
    ys = np.array(sorted(set(float(v) for v in ys)), dtype=np.float32)
    g = np.empty((m, 2), np.float32)
    g[:, 0] = xs[np.arange(m) % xs.size]
    g[:, 1] = ys[(np.arange(m) * 7 + np.arange(m) // xs.size) % ys.size]
    return g, xs.size, ys.size


def census(q):
    """静态普查：复刻归核/归子格的谓词，数每条查询被多少方认领（不看 kernel）。

    双闭 vs 左闭右开 的差别只在边界点上，因此这里能直接给出"这条用例到底压不压到平局"。
    """
    cw, rh, sw, sh, X0, Y0 = bounds()
    mnx, mny = F(0.0), F(0.0)
    out = {}
    for mode in ('closed', 'halfopen'):
        # 归核：40 个 (col, rw) 盒；子格只在"认领该查询的那个核"内部数（kernel 就是这么做的）
        ncore = np.zeros(q.shape[0], np.int32)
        nsub_own = np.zeros(q.shape[0], np.int32)
        for bid in range(40):
            col, rw = bid & 7, bid >> 3
            qx0 = F(-3.0e38) if col == 0 else X0[col]
            qx1 = F(3.0e38) if col == 7 else F(X0[col] + cw)
            qy0 = F(-3.0e38) if rw == 0 else Y0[rw]
            qy1 = F(3.0e38) if rw == 4 else F(Y0[rw] + rh)
            if mode == 'closed':
                hit = (q[:, 0] >= qx0) & (q[:, 0] <= qx1) & (q[:, 1] >= qy0) & (q[:, 1] <= qy1)
            else:
                hit = (q[:, 0] >= qx0) & (q[:, 0] < qx1) & (q[:, 1] >= qy0) & (q[:, 1] < qy1)
            ncore += hit.astype(np.int32)
            ns = np.zeros(q.shape[0], np.int32)
            for s in range(40):
                scx, scy = s & 7, s >> 3
                cx0 = F(-3.0e38) if scx == 0 else F(X0[col] + F(sw * F(scx)))
                cx1 = F(3.0e38) if scx == 7 else F(X0[col] + F(sw * F(scx + 1)))
                cy0 = F(-3.0e38) if scy == 0 else F(Y0[rw] + F(sh * F(scy)))
                cy1 = F(3.0e38) if scy == 4 else F(Y0[rw] + F(sh * F(scy + 1)))
                if mode == 'closed':
                    h2 = (q[:, 0] >= cx0) & (q[:, 0] <= cx1) & (q[:, 1] >= cy0) & (q[:, 1] <= cy1)
                else:
                    h2 = (q[:, 0] >= cx0) & (q[:, 0] < cx1) & (q[:, 1] >= cy0) & (q[:, 1] < cy1)
                ns += h2.astype(np.int32)
            nsub_own = np.maximum(nsub_own, np.where(hit, ns, np.int32(0)))
        out[mode] = (int((ncore > 1).sum()), int(ncore.max()),
                     int((nsub_own > 1).sum()), int(nsub_own.max()),
                     int((ncore == 0).sum()), int((nsub_own == 0).sum()))
    print('平局普查（%d 条查询）：' % q.shape[0])
    for mode in ('closed', 'halfopen'):
        a, b, cc, d, e, f = out[mode]
        print('  %-9s 归核：被多核认领 %4d 条 / 最多 %d 核 / 无人认领 %d 条    '
              '归子格：被多格认领 %4d 条 / 最多 %d 格 / 无格认领 %d 条'
              % (mode, a, b, e, cc, d, f))
    return out


def check(ab_mod, exe, c, out, tag):
    raw, err = ab_mod.run(exe, c, out, 40)
    st = RS.parse_all(err or '')
    if raw is None:
        print('%-10s CRASH %s' % (tag, (err or '')[-300:]))
        return None, st
    v = np.array([int(t) for t in raw.split()[1:]], dtype=np.int64)
    g = ab_mod.REF.golden(c, RS.cell_name(c))
    mm, kk = int(c.y.shape[0]), int(c.k)
    if v.size != 2 * mm * kk:
        print('%-10s LEN %d != %d' % (tag, v.size, 2 * mm * kk))
        return None, st
    d = int((v.reshape(2, mm, kk) != g.reshape(2, mm, kk)).sum())
    print('%-10s 差异 %d tok  查询涉 %d  %.0f ms  sort32=%d mrg=%d csrok=%d csrno=%d'
          % (tag, d, len(set(np.nonzero(v.reshape(2, mm, kk) != g.reshape(2, mm, kk))[1].tolist())),
             st.get('ms', 0), st.get('sort32', 0), st.get('mrg', 0),
             st.get('csrok', 0), st.get('csrno', 0)))
    return d, st


def main():
    power = '--power' in sys.argv
    pts = make_pts(N)
    q, nx, ny = make_q(M)
    print('点云 %s  x[%.3f,%.3f] y[%.3f,%.3f] | 查询 %s  x档 %d y档 %d'
          % (pts.shape, pts[:, 0].min(), pts[:, 0].max(), pts[:, 1].min(), pts[:, 1].max(),
             q.shape, nx, ny))
    c = ab.REF._mk_case(pts, q, np.float32(R), K, [0, N], [0, M],
                        ignore_same=False, dtype='f32')
    cen = census(q)
    assert cen['halfopen'][0] == 0 and cen['halfopen'][2] == 0, '半开区间下不该有平局/漏认领'
    assert cen['halfopen'][4] == 0 and cen['halfopen'][5] == 0, '半开区间下不该有漏网查询'
    src = io.open(P, 'rb').read()
    src0 = src
    try:
        exe, cdt = RS.build_exe(PKG, '_edge')
        print('build', os.path.basename(exe), '%.2fs' % cdt)
        d, st = check(ab, exe, c, os.path.join(ISO, 'o_edge.txt'), 'open[lo,hi)')
        ok = (d == 0 and st.get('csrok') == 40)
        print('主判据:', 'PASS' if ok else 'FAIL')
        bad = 0 if ok else 1

        if power:
            # 退化成双闭区间：四条 LT -> LE
            pat = src
            for mk in (b'mkB', b'mkD'):
                for cnt in (b'(uint32_t)cnt', b'(uint32_t)nqc'):
                    old = b'CompareScalar(' + mk + b', tB, 0.0f, CMPMODE::LT, ' + cnt + b');'
                    new = old.replace(b'CMPMODE::LT', b'CMPMODE::LE')
                    assert pat.count(old) == 1, (mk, cnt, pat.count(old))
                    pat = pat.replace(old, new)
            print('把 4 处子格/归核 LT 改成 LE（双闭回归）...')
            io.open(P, 'wb').write(pat)
            exe2, cdt2 = RS.build_exe(PKG, '_edgeclo')
            print('build', os.path.basename(exe2), '%.2fs' % cdt2)
            d2, st2 = check(ab, exe2, c, os.path.join(ISO, 'o_edge_closed.txt'), 'closed[lo,hi]')
            print('检出力:', 'PASS（双闭确实被这个用例抓到）' if (d2 or 0) > 0 else
                  'WARN（双闭也 0 差异 ⇒ 本用例对平局无检出力）')
        return bad
    finally:
        if io.open(P, 'rb').read() != src0:
            io.open(P, 'wb').write(src0)
        import hashlib
        cur = io.open(P, 'rb').read()
        print('源已复原 md5', hashlib.md5(cur).hexdigest(), 'bytes', len(cur),
              'CRLF', cur.count(b'\r\n'))
        assert cur == src0, 'SOURCE NOT RESTORED'


if __name__ == '__main__':
    sys.exit(main())
