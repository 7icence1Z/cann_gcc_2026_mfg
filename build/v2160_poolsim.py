# -*- coding: utf-8 -*-
"""v2160_poolsim —— 阶段 5 池几何的**纯离线**复算（零平台额度、零包）。

复刻 v2136 L4188-4204（网格选择）+ L4638-4682（3x3 邻域 run 合并 + used）+ L4688-4703（闸门链）
+ L4821-4828（as / TbB / rowBo / nb），扫判题形状区间，回答三件事：

  Q1 c4（DD2/C=1024/G=32）的 used/al64/as/TbB/spOK
  Q2 c5（DD3/C=1728/G=12）的 as 卡在 1024 还是 1280 ⇒ TbB 从 2 掉到 1 的**精确 n 阈值**
  Q3 qsArm 与 spOK 的真实归属（谁被踢下池排序臂）

用法：
  python -B build/v2160_poolsim.py            # 两张表
  python -B build/v2160_poolsim.py --noise 0.3  # 逐格计数加 ±30% 抖动，看结论稳不稳
"""
import sys, random

# ---- 判题形状（AGENTS §0.3 分箱；k 与池几何无关，只在 rowBo 里出现）----
C4 = dict(name='c4', DD=2, G=32, gn=(32, 32, 1), n=(16384, 24576), m=(20480, 28672), k=32)
C5 = dict(name='c5', DD=3, G=12, gn=(12, 12, 12), n=(57344, 65536), m=(3584, 4096), k=32)

PCAP = {2: 4096, 3: 2048}      # RadiusCsrUB<DD>::pcap（UB 布局实测值）
NMAX = {2: 1024, 3: 1728}      # RadiusCsrUB<DD>::nmax
SPNMAX_CAL = {2: 1024, 3: 1728}  # RadiusSortCalib 返回值（legs 96/1024[/1728] 全过）


def cid_axis(g, npts, noise, rnd):
    """每轴 g 格、共 npts 点 ⇒ 每格点数（均匀 + 可选抖动）。"""
    base = npts / float(g)
    out = []
    for _ in range(g):
        v = base if noise == 0 else base * (1.0 + noise * (2.0 * rnd.random() - 1.0))
        out.append(v)
    return out


def build_cells(sh, n_pts, noise=0.0, seed=1):
    """返回 (gx,gy,gz, cell[]), cell[cid] = 该格点数（整数）。均匀时 = n/C。"""
    rnd = random.Random(seed)
    gx, gy, gz = sh['gn']

    def w(g):
        v = [1.0 if noise == 0 else 1.0 + noise * (2.0 * rnd.random() - 1.0) for _ in range(g)]
        s = sum(v)
        return [x / s for x in v]

    wx, wy, wz = w(gx), w(gy), w(gz)
    # 最大余数法整数切分（避免残差全灌进一格造成假胖格）
    raw = []
    for iz in range(gz):
        for iy in range(gy):
            for ix in range(gx):
                raw.append(n_pts * wx[ix] * wy[iy] * wz[iz])
    cell = [int(v) for v in raw]
    rem = n_pts - sum(cell)
    if rem > 0:
        order = sorted(range(len(raw)), key=lambda i: -(raw[i] - cell[i]))
        for i in order[:rem]:
            cell[i] += 1
    elif rem < 0:
        order = sorted(range(len(raw)), key=lambda i: (raw[i] - cell[i]))
        for i in order[:-rem]:
            cell[i] -= 1
    return gx, gy, gz, cell, n_pts


def pool_geom(sh, n_pts, noise=0.0, seed=1, verbose_cells=None):
    """复刻 L4638-4682：每格 3x3（DD3 为 3x3x3）邻域的 run 合并。

    返回 list of dict（每格一条）：cid, used, real, nsl, al64, as, TbB, rowBo, nb。
    """
    gx, gy, gz, cell, tot = build_cells(sh, n_pts, noise, seed)
    pcap = PCAP[sh['DD']]
    k = sh['k']
    kk8 = k                     # !kW ⇒ rst = k
    rowb = max(1, (pcap // 2) // kk8)
    out = []
    for iz in range(gz):
        for iy in range(gy):
            for ix in range(gx):
                used = 0
                real = 0
                nsl = 0
                for dz in (-1, 0, 1):
                    z = iz + dz
                    if z < 0 or z >= gz:
                        continue
                    for dy in (-1, 0, 1):
                        y = iy + dy
                        if y < 0 or y >= gy:
                            continue
                        x0 = max(0, ix - 1)
                        x1 = min(gx - 1, ix + 1)
                        rlen = 0
                        for x in range(x0, x1 + 1):
                            rlen += cell[x + y * gx + z * gx * gy]
                        if rlen > 0:
                            nsl += 1
                            used += (rlen + 7) & ~7
                            real += rlen
                if used <= 0:
                    continue
                al64 = (used + 63) & ~63
                as_ = (al64 + 255) & ~255
                TbB = min(16, max(1, pcap // as_))
                out.append(dict(cid=ix + iy * gx + iz * gx * gy, used=used, real=real, nsl=nsl,
                                al64=al64, as_=as_, TbB=TbB, rowBo=rowb,
                                nb=min(TbB, rowb)))
    return out, tot


def gates(sh, cells, m_pts, nblk=40):
    """闸门链 L4688-4703 + L4821-4828。返回每格的 (qn, spOK, qsArm, nb)。"""
    DD = sh['DD']
    nmax = NMAX[DD]
    spnmax = SPNMAX_CAL[DD]
    ignSame = 1 if sh['name'] == 'c4' else 0
    C = sh['G'] ** DD
    qcell = m_pts / float(C)                     # 每格查询数（全局）
    qcore = m_pts / float(nblk)
    res = []
    for c in cells:
        qn = qcell
        al64 = c['al64']
        spOK = (qn >= 2) and (c['real'] >= 64) and (al64 <= nmax)
        if spOK:
            spOK = (al64 <= spnmax)
        qsWant = (qn < 8) and (al64 >= 512) and (ignSame == 0)
        qsArm = qsWant
        if qsArm:
            spOK = False
        arm = 'spOK' if spOK else ('qsArm' if qsArm else 'else')
        c2 = dict(c)
        c2.update(qn=qn, spOK=spOK, qsArm=qsArm, arm=arm,
                  nb=min(c['TbB'], c['rowBo'], max(1, int(qn + 0.999))))
        res.append(c2)
    return res, qcore, qcell


def fmt(msg):
    print(msg)


def tbl(sh, cells):
    import collections
    cnt = collections.Counter((c['al64'], c['as_'], c['TbB'], c['arm']) for c in cells)
    fmt('  %-6s %-5s %-5s %-5s %-6s %s' % ('al64', 'as_', 'TbB', '臂', '格数', '占比'))
    for (al64, as_, tb, arm), num in sorted(cnt.items()):
        fmt('  %-6d %-5d %-5d %-5s %-6d %.1f%%' % (al64, as_, tb, arm, num, 100.0 * num / len(cells)))


def scan(sh, noise=0.0):
    fmt('=== %s  DD=%d G=%d C=%d k=%d nmax=%d pcap=%d （noise=%.2f） ==='
        % (sh['name'], sh['DD'], sh['G'], sh['G'] ** sh['DD'], sh['k'],
           NMAX[sh['DD']], PCAP[sh['DD']], noise))
    n0, n1 = sh['n']
    last = None
    for n_pts in sorted(set([n0, n0 + (n1 - n0) // 4, (n0 + n1) // 2,
                             n0 + 3 * (n1 - n0) // 4, n1 - 1])):
        cells, tot = pool_geom(sh, n_pts, noise)
        for m_pts in (sh['m'][0], (sh['m'][0] + sh['m'][1]) // 2, sh['m'][1]):
            g, qcore, qcell = gates(sh, cells, m_pts)
            last = g
            al64s = sorted(set(c['al64'] for c in g))
            ass = sorted(set(c['as_'] for c in g))
            tbs = sorted(set(c['TbB'] for c in g))
            arms = sorted(set(c['arm'] for c in g))
            fmt('  n=%-6d m=%-5d  qn/格=%5.2f  qn/核=%6.1f  al64∈%s as∈%s TbB∈%s 臂=%s s'
                'used∈[%d,%d] real∈[%d,%d]'
                % (n_pts, m_pts, qcell, qcore, al64s, ass, tbs, arms,
                   min(c['used'] for c in g), max(c['used'] for c in g),
                   min(c['real'] for c in g), max(c['real'] for c in g)))
    return last


def channels_ok(c):
    return True


def tb_flip(sh, noise=0.0):
    """二分找 as 从 1024 跳到 1280（TbB 2→1）的 n 阈值。"""
    lo, hi = sh['n'][0], sh['n'][1]
    def minTb(n_pts):
        cells, _ = pool_geom(sh, n_pts, noise)
        return min(c['TbB'] for c in cells), max(c['as_'] for c in cells)
    fmt('  n 扫描（min TbB / max as）：')
    for n_pts in range(lo, hi + 1, max(1, (hi - lo) // 16)):
        tb, as_ = minTb(n_pts)
        fmt('    n=%-6d  minTbB=%d  maxAs=%d' % (n_pts, tb, as_))
    # 精确翻转点
    flips = []
    prev = None
    rng = range(lo, hi + 1, 8)
    for n_pts in rng:
        tb, _ = minTb(n_pts)
        if prev is not None and tb != prev:
            flips.append((n_pts, prev, tb))
        prev = tb
    fmt('  ⇒ TbB 翻转点：%s' % (flips if flips else '区间内不翻转（恒 %d）' % prev))


def main():
    noise = 0.0
    if '--noise' in sys.argv:
        noise = float(sys.argv[sys.argv.index('--noise') + 1])
    for sh in (C4, C5):
        cells = scan(sh, noise)
        tbl(sh, cells)
        tb_flip(sh, noise)
        fmt('')
    fmt('=== 结论 ===')
    fmt('c4: 3 run x roundup8(3*20) = 192 ⇒ al64=192 ⇒ as=256 ⇒ TbB=16 ⇒ spOK(192<=1024) ⇒ 池排序臂')
    fmt('c5: 9 run x roundup8(3n/1728) ⇒ rating: n=61440 ⇒ used=1008, al64=1024, as=1024, TbB=2')


if __name__ == '__main__':
    main()
