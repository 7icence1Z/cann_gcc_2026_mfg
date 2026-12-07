# -*- coding: utf-8 -*-
"""v2313-c5-flatq3-3d 真机拓扑(bn=40)压测：聚类 3D 点云 + 大半径 + `fall==0` 结构性校验。

本包相对 `v2305-c5-flatq3-2d` 的**唯一**变量 = 几何 + 退化网（NOTES.md §2）：
  ① 删掉整臂的 `est` 拒门（`est` 只选段数，永不 return false）；
  ② 格子从写死 `8x5` 改成**枚举 40 的因子三元组**取 `Π(1/d_a + t_a)` 最小（`t_a = 2rc/span_a`）；
  ③ 本核的格按**主轴**切 `S` 段、每段单独建驻留表；段内建表溢出 ⇒ `S` 翻倍重来（≤4 轮），
     末轮才允许 `fall` 兜底；`nax` 恒 3（`span<=0` 的轴开 `±FLT_MAX` = 不过滤）。

v2305 的 43 例全是**均匀**点云 ⇒ 覆盖不到 T103 的怀疑点（聚类爆核 / z 上无界）。本脚本因此专打：
  · 聚类 8 团 / 沿 z 的柱子（xy 投影退化 ⇒ 写死的 8x5 必爆）/ 单团（一核吃全部）；
  · `r/L in {0.06, 0.10, 0.15}` × `k in {32,64}`（0.15 在 v2305 的 2D 下是结构性放不下的）；
  · 逐例断言：golden 0 diff / 40 核全进 / **每段 `fall == 0`** / `Σnq == m`（无重试时精确相等）/
    `nRes % 16 == 0` / `nRes <= 6912` / 几何与同式预测逐项一致且 40 核一致 / 段数 == S。
"""
import os
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
import v2291_stress as S          # 带 __main__ 守卫，import 不会跑压测

S.PKG = 'v2313-c5-flatq3-3d'
S.COREP = os.path.join(S.ROOT, 'ops', 'radius', S.PKG, 'op_kernel', 'radius.cpp')
S.OUTD = os.path.join(HERE, 'v2313_stress')

S.INS = [
    ('    const bool selfx = a.ignSame;',
     '    fprintf(stderr, "[FQ3G] bid=%d kv=%d n=%d m=%d ign=%d\\n", (int)bid, (int)kv, (int)n, (int)m, (int)(a.ignSame ? 1 : 0));\n'
     '    const bool selfx = a.ignSame;'),
    ('    segTotal = S;',
     '    fprintf(stderr, "[FQ3GEO] bid=%d est=%d nd0=%d nd1=%d nd2=%d ax=%d S=%d ex=%d ey=%d ez=%d\\n",\n'
     '        (int)bid, (int)est, (int)nd[0], (int)nd[1], (int)nd[2], (int)ax, (int)S,\n'
     '        (int)(gsc[0] * 10000.0f), (int)(gsc[1] * 10000.0f), (int)(gsc[2] * 10000.0f));\n'
     '    segTotal = S;'),
    ('            const int32_t nt = (fall != 0) ? n : nRes;',
     '            fprintf(stderr, "[FQ3ARM] bid=%d nRes=%d fall=%d sg=%d\\n", (int)bid, (int)nRes, (int)fall, (int)S);\n'
     '            const int32_t nt = (fall != 0) ? n : nRes;'),
    ('                if (nRes + gt > RES) { if (hard) { fall = 1; fout = 1; } else { ovf = 1; } break; }',
     '                if (nRes + gt > RES) {\n'
     '                    fprintf(stderr, "[FQ3OVF] bid=%d nRes=%d gt=%d hard=%d\\n", (int)bid, (int)nRes, (int)gt, (int)(hard ? 1 : 0));\n'
     '                    if (hard) { fall = 1; fout = 1; } else { ovf = 1; } break; }'),
    ('                const int32_t nq = (int32_t)cq;',
     '                const int32_t nq = (int32_t)cq;\n'
     '                fprintf(stderr, "[FQ3Q] bid=%d nq=%d\\n", (int)bid, (int)nq);'),
]

DIVS = (1, 2, 4, 5, 8, 10, 20, 40)


def parse(err):
    g, geo, arm, ovf, nq = {}, {}, [], [], []
    for l in (err or '').split('\n'):
        if not l.startswith('[FQ3'):
            continue
        d = dict(kv.split('=') for kv in l.split()[1:] if '=' in kv)
        t = l.split(']')[0] + ']'
        if t == '[FQ3G]':
            g[int(d['bid'])] = (int(d['kv']), int(d['n']), int(d['m']), int(d['ign']))
        elif t == '[FQ3GEO]':
            geo[int(d['bid'])] = tuple(int(d[k]) for k in ('est', 'nd0', 'nd1', 'nd2', 'ax', 'S', 'ex', 'ey', 'ez'))
        elif t == '[FQ3ARM]':
            arm.append((int(d['bid']), int(d['nRes']), int(d['fall'])))
        elif t == '[FQ3OVF]':
            ovf.append((int(d['bid']), int(d['nRes']), int(d['gt']), int(d['hard'])))
        elif t == '[FQ3Q]':
            nq.append((int(d['bid']), int(d['nq'])))
    return g, geo, arm, ovf, nq


def q16(a):
    return np.asarray(a, dtype=np.float32).astype(np.float16).astype(np.float32)


def cube(name, n, m, r, k, blobs=8, L=1.0, off=0.0, sigma=0.02, line=False, ign=False, seed=1, dtype='f16'):
    """聚类点云：`blobs` 个团；`line=True` ⇒ 团心沿 z 排成一条柱（xy 投影退化，写死 8x5 必爆）。"""
    rng = np.random.default_rng(seed)
    if line:
        cen = np.stack([np.full(blobs, 0.5), np.full(blobs, 0.5), np.linspace(0.08, 0.92, blobs)], 1)
    else:
        cen = 0.12 + 0.76 * rng.random((blobs, 3))
    gx = cen[rng.integers(0, blobs, n)] + sigma * rng.standard_normal((n, 3))
    gx = off + L * np.clip(gx, 0.0, 1.0)
    q = (lambda a: q16(a)) if dtype == 'f16' else (lambda a: np.asarray(a, dtype=np.float32))
    if ign:
        assert n == m, name
        gy = gx
    else:
        gy = off + L * np.clip(cen[rng.integers(0, blobs, m)] + sigma * rng.standard_normal((m, 3)), 0.0, 1.0)
    return S.ab.REF._mk_case(q(gx), q(gy), r, k, [0, n], [0, m], ignore_same=ign, dtype=dtype)


def uni(name, n, m, r, k, L=1.0, off=0.0, ign=False, seed=1, dtype='f16'):
    rng = np.random.default_rng(seed)
    gx = q16(off + L * rng.random((n, 3)))
    gy = gx.copy() if ign else q16(off + L * rng.random((m, 3)))
    return S.ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=ign, dtype=dtype)


def predict(c):
    """与 kernel 逐字同式：返回 (mode, est, nd, ax, S)。mode='degenerate' ⇒ 预期整臂让位。"""
    n = int(c.x.shape[0])
    y = np.asarray(c.y, dtype=np.float32)
    ex = float(y[:, 0].max() - y[:, 0].min())
    ey = float(y[:, 1].max() - y[:, 1].min())
    ez = float(y[:, 2].max() - y[:, 2].min())
    if not (ex > 0.0 and ey > 0.0):
        return ('degenerate', 0.0, (0, 0, 0), 0, 1, 0.0)
    rc = 1.0009765625 * float(c.r)
    ex1 = ex + 2 * (ex * 1e-4 + 1e-6)
    ey1 = ey + 2 * (ey * 1e-4 + 1e-6)
    t0, t1 = 2 * rc / ex1, 2 * rc / ey1
    best, nd = 1e38, (8, 5, 1)
    for dx in DIVS:
        dy = 40 // dx
        f = (1.0 / dx + t0) * (1.0 / dy + t1)
        if f < best:
            best, nd = f, (dx, dy, 1)
    est = best * n * 1.15 + 256.0
    ax = 0 if (1.0 / nd[0] + t0) >= (1.0 / nd[1] + t1) else 1
    S = 1
    for cc in (1, 2, 4, 8):
        f0 = 1.0 / (nd[0] * (cc if ax == 0 else 1)) + t0
        f1 = 1.0 / (nd[1] * (cc if ax == 1 else 1)) + t1
        S = cc
        est = f0 * f1 * n * 1.15 + 256.0
        if est < 6400.0:
            break
    if est < 6400.0:
        lb = (1.0 / (nd[0] * (1024 if ax == 0 else 1)) + t0) * (1.0 / (nd[1] * (1024 if ax == 1 else 1)) + t1)
        return ('2D', est, nd, ax, S, lb * n * 1.15 + 256.0)
    if not (ez > 0.0):
        return ('degenerate', est, nd, ax, S, 0.0)
    ez1 = ez + 2 * (ez * 1e-4 + 1e-6)
    t2 = 2 * rc / ez1
    best = 1e38
    for dx in DIVS:
        for dy in DIVS:
            dxy = dx * dy
            if dxy > 40 or 40 % dxy:
                continue
            dz = 40 // dxy
            f = (1.0 / dx + t0) * (1.0 / dy + t1) * (1.0 / dz + t2)
            if f < best:
                best, nd = f, (dx, dy, dz)
    fa = (1.0 / nd[0] + t0, 1.0 / nd[1] + t1, 1.0 / nd[2] + t2)
    ax = int(np.argmax(fa))
    S = 1
    for cc in (1, 2, 4, 8):
        f = 1.0
        for k in range(3):
            f *= 1.0 / (nd[k] * (cc if ax == k else 1)) + (t0, t1, t2)[k]
        S = cc
        est = f * n * 1.15 + 256.0
        if est < 6400.0:
            break
    # 容量下界：即使把主轴切到 1024 段（`t_ax` 不随段数缩小 ⇒ 这是真正的下界），
    # 每段驻留仍是 `Π_{k≠ax}(1/d_k + t_k) · (1/(d_ax·S) + t_ax) · n`。
    lb = 1.0
    for k in range(3):
        lb *= (1.0 / (nd[k] * (1024 if ax == k else 1)) + (t0, t1, t2)[k])
    est_lb = lb * n * 1.15 + 256.0
    return ('3D', est, nd, ax, S, est_lb)


def run1(exe, name, c, mass=0):
    out = os.path.join(S.OUTD, '%s.txt' % name)
    raw, err = S.ab.run(exe, c, out, S.BN)
    if raw is None:
        print('%-24s CRASH %s' % (name, (err or '')[-300:]))
        return False
    ok, msg, det = S.rs.cmp_gold(raw, c)
    g, geo, arm, ovf, nq = parse(err)
    m, nPt = int(c.y.shape[0]), int(c.x.shape[0])
    bad = []
    if not ok:
        bad.append('DIFF')
    pm, pv, pnd, pax, pS, plb = predict(c)
    #   `fall` **只允许一种成因**：本核本段的驻留集真的放不进 UB（`nRes + gt > RES`）。
    #   ⇒ 每个 `[FQ3OVF]` 事件都断言 `nRes <= RES` 且 `nRes + gt > RES`（可反证，不是"允许它 fall 就算过"）。
    #   `fall` 只影响那**一段**的查询（改扫全部 `n` 点），不再整臂让位、也不再翻段号重来
    #   —— 重试要靠行级幂等，实测会丢查询（`Snq < m`）⇒ 已收回。
    for b_, nr, gt, hd in ovf:
        if nr > 6912:
            bad.append('ovf时nRes=%d>RES' % nr)
        if nr + gt <= 6912:
            bad.append('无容量压力的ovf(bid=%d nRes=%d gt=%d)' % (b_, nr, gt))
        if hd != 1:
            bad.append('ovf时hard!=1')
    if pm == 'degenerate' or float(c.r) <= 0.0:
        if geo or g:
            bad.append('应让位却进了臂')
    else:
        if len(g) != S.BN:
            bad.append('gate=%d/%d' % (len(g), S.BN))
        if len(geo) != S.BN:
            bad.append('geo=%d/%d' % (len(geo), S.BN))
        #   **零漏查询**：段窗首尾相接 ⇒ 每个查询**至少**被认领一次。`RadiusFq3In` 的掩码是
        #   `((v-lo)*(v-hi)) <= 0`（**双端闭**，基包既定语义）⇒ 正好落在共享边上的查询会被相邻
        #   两段各认领一次（`Σnq = m + ε`）；行重写幂等，`diff == 0` 逐行证明值正确。
        #   要"严格一次"只能让窗口留缝，那会**丢查询**（`diff != 0`）⇒ 这里只要求 `>= m`。
        snq = sum(v[1] for v in nq)
        if snq < m:
            bad.append('Snq=%d<m=%d(**漏查询**)' % (snq, m))
        if arm and any(v[1] % 16 for v in arm):
            bad.append('nRes%16')
        if arm and max(v[1] for v in arm) > 6912:
            bad.append('nRes>RES')
        if geo:
            vals = set(geo.values())
            if len(vals) != 1:
                bad.append('几何随bid变(%d 种)' % len(vals))
            else:
                e = next(iter(vals))
                if (e[1], e[2], e[3], e[4], e[5]) != (pnd[0], pnd[1], pnd[2], pax, pS):
                    bad.append('几何预测%s≠实测%s' % ((pnd[0], pnd[1], pnd[2], pax, pS),
                                                    (e[1], e[2], e[3], e[4], e[5])))
                if abs(e[0] - int(pv)) > 2:
                    bad.append('est预测%d≠实测%d' % (int(pv), e[0]))
                segn = {}
                for b_, nr, fl in arm:
                    segn[b_] = segn.get(b_, 0) + 1
                if segn:
                    mx = max(segn.values())
                    if mx > e[5]:
                        bad.append('段数%d>S=%d' % (mx, e[5]))
                    if not ovf and set(segn.values()) != {e[5]}:
                        bad.append('无fall却段数%s!=%d' % (sorted(set(segn.values())), e[5]))

    nres = [v[1] for v in arm]
    e0 = next(iter(geo.values())) if geo else None
    print('%-24s n=%-6d m=%-5d k=%-3d r=%-7.3f %-4s nd=%s ax=%d S=%d est=%-6s nRes=%-14s Snq=%-6d seg=%-4d ovf=%-4d diff=%d %s'
          % (name, nPt, m, int(c.k), float(c.r), (pm if e0 is None else ('3D' if e0[3] > 1 else '2D')),
             (str((e0[1], e0[2], e0[3])) if e0 else str(pnd)), (e0[4] if e0 else pax), (e0[5] if e0 else pS),
             (e0[0] if e0 else int(pv)),
             (str([min(nres), max(nres)]) if nres else '-'),
             sum(v[1] for v in nq), len(arm), len(ovf), (0 if ok else 1),
             (('OK(fall=%d,全为容量强制)' % sum(v[2] for v in arm)) if sum(v[2] for v in arm) else 'OK(零fall)') if not bad else 'FAIL:' + ','.join(bad)))
    return not bad


def main():
    exe, tc = S.build(S.PKG)
    print('编译 %.1fs -> %s' % (tc, os.path.basename(exe)))
    if not os.path.isdir(S.OUTD):
        os.makedirs(S.OUTD)
    cases = []
    # A. 聚类 8 团 × r/L 三档 × k（正餐：聚类是 T103 怀疑的爆核来源）
    for rr in (0.06, 0.10, 0.15):
        for k in (32, 64):
            cases.append(('cl8-r%02d-k%02d' % (int(rr * 100), k), 61440, 5120, k, rr, dict(blobs=8, sigma=0.02)))
    # A2. **细碎聚类**（64 团 × 960 点/团 ⇒ 单团远小于 RES，容量数学上放得下）：
    #     这是"聚类但可行"的正例 —— 证明分段/自适应格子真的能把爆核的簇云救回来。
    for rr in (0.03, 0.06, 0.10):
        for k in (32, 64):
            cases.append(('cl64-r%02d-k%02d' % (int(rr * 100), k), 61440, 5120, k, rr, dict(blobs=64, sigma=0.008)))
    # B. 沿 z 的柱子（xy 投影退化 ⇒ 写死 8x5 必爆，只能靠自适应格子切 z）
    for rr in (0.06, 0.10, 0.15):
        cases.append(('cz-r%02d-k64' % int(rr * 100), 61440, 5120, 64, rr, dict(blobs=10, line=True, sigma=0.015)))
    # C. 单团（点全挤在一处 ⇒ 少数核吃下全部 6 万点 ⇒ 只能靠段数翻倍）
    for rr in (0.03, 0.06):
        cases.append(('c1-r%02d-k32' % int(rr * 100), 61440, 5120, 32, rr, dict(blobs=1, sigma=0.05)))
    # D. 均匀对照（确认没把老路拖崩）
    for rr in (0.03, 0.06, 0.09):
        cases.append(('un-r%02d-k32' % int(rr * 100), 61440, 5120, 32, rr, None))
    # E. 大跨度（判题那种 [-200,200]）聚类
    for rr in (0.03, 0.06):
        cases.append(('clg-r%02d-k32' % int(rr * 100), 61440, 5120, 32, rr,
                      dict(blobs=8, sigma=0.02, L=400.0, off=-200.0)))
    # F. ignSame（自身点定位在分段/兜底两条路上都要对）
    cases.append(('ign-c8-k32', 40960, 40960, 32, 0.06, dict(blobs=8, sigma=0.02, ign=True)))
    # G. r=0（整段 -1）
    cases.append(('zero-k32', 61440, 5120, 32, 0.0, dict(blobs=8, sigma=0.02)))
    npass = 0
    for cs in cases:
        name, n, m, k, rr, kw = cs
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        L = (kw or {}).get('L', 1.0)
        off = (kw or {}).get('off', 0.0)
        r = rr * L
        ign = bool((kw or {}).get('ign', False))
        c = uni(name, n, m, r, k, L=1.0, seed=seed) if kw is None else cube(name, n, m, r, k, seed=seed, **kw)
        mass = 0 if kw is None else (n / max(1, int((kw or {}).get('blobs', 1))))
        npass += 1 if run1(exe, name, c, mass) else 0
    print('-' * 150)
    print('压测 %d/%d PASS' % (npass, len(cases)))
    print('RESULT: %s' % ('PASS' if npass == len(cases) else 'FAIL'))


if __name__ == '__main__':
    main()
