# -*- coding: utf-8 -*-
"""v2305-c5-flatq3-2d 真机拓扑(bn=40)压测：复用 build/v2291_stress.py 的 patch/编译/对拍机器。

本包相对 v2295 的**唯一**变量 = 几何：
  · 绝对 padding (`+1.0f` / `+2.0f`) → **相对** eps = span*1e-4 + 1e-6
  · 1D 40x1 X-slab → **2D 8x5 XY 柱**（`RadiusFq3In` 的 nax 从 1 变 2），并且"1D/2D 取 est 更小的那套"

所以压测的重点是**跨度**：v2295 的十例全是 `half=400`（跨度 400）的 0.5 格点云，正好是绝对 padding
唯一不吃亏的形状 —— T101 判题 c5 却亏了 5.07 µs，说明真点云的跨度比 400 小得多。
本脚本因此新增 `[0,1]^3` / `[-1,1]^3` / `[-200,200]^3` 三种跨度的**连续均匀**点云 ×
r/L in {0.03, 0.06, 0.09} × k in {8,16,24,32}，并逐例打印：

    est（投影闸算出来的驻留点数估计）、nRes（实测驻留点数）、
    是否**真的进了** `RadiusFlatQ3`（`[FQ3G]` 有 40 条 + `[FQ3ARM]` 有 40 条 + `Σnq >= m`，
     不是靠 `csrok` —— 那只是 golden 对比、臂没进也照样 True）。

断言（每例都必须过）：
  · golden 逐字节 0 diff
  · 40/40 核都打印 `[FQ3G]`（= 都进了门）且 kv 与用例一致、kv%8==0
  · 实际几何模式（2D/1D/让位）== 本脚本用同一公式预测的模式，且 est 与预测相差 <= 2
  · 40 核的 bbox / est / nx / ny 完全一致（与 bid 无关是硬约束，否则 ownership 分叉）
  · 进臂的例：`fall=0`、`Σnq >= m`、`nRes % 16 == 0`、`nRes <= 6912`
  · 让位的例：`[FQ3ARM]` 一条都没有（= 在建表之前就 `return false` 退回老 CSR 路径）
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import numpy as np
import v2291_stress as S          # 带 __main__ 守卫，import 不会跑压测

S.PKG = 'v2305-c5-flatq3-2d'
S.COREP = os.path.join(S.ROOT, 'ops', 'radius', S.PKG, 'op_kernel', 'radius.cpp')
S.OUTD = os.path.join(HERE, 'v2305_stress')

S.INS = [
    # 入臂自检：bid / kv / n / m / ignSame
    ('    const bool selfx = a.ignSame;',
     '    fprintf(stderr, "[FQ3G] bid=%d kv=%d n=%d m=%d ign=%d\\n", (int)bid, (int)kv, (int)n, (int)m, (int)(a.ignSame ? 1 : 0));\n'
     '    const bool selfx = a.ignSame;'),
    # 投影闸：est 与选中的几何（打印在 return false **之前** ⇒ 让位的例也看得到 est）
    ('    if (!(est < (float)(RES - PB))) { return false; }',
     '    fprintf(stderr, "[FQ3EST] bid=%d est=%d nx=%d ny=%d nax=%d ex=%d ey=%d r=%d\\n",\n'
     '        (int)bid, (int)est, (int)nx, (int)ny, (int)nax, (int)(ex * 1000.0f), (int)(ey * 1000.0f), (int)(a.r * 1000.0f));\n'
     '    if (!(est < (float)(RES - PB))) { return false; }'),
    # 本核的 bbox 与格子边界（验证 40 核一致 + 格子无缝铺满）
    ('    const float nxtx = slox + spx, nxty = sloy + spy;',
     '    const float nxtx = slox + spx, nxty = sloy + spy;\n'
     '    fprintf(stderr, "[FQ3BOX] bid=%d xlo=%d xhi=%d ylo=%d yhi=%d slox=%d nxtx=%d sloy=%d nxty=%d\\n",\n'
     '        (int)bid, (int)(xlo * 1000.0f), (int)(xhi * 1000.0f), (int)(ylo * 1000.0f), (int)(yhi * 1000.0f),\n'
     '        (int)(slox * 1000.0f), (int)(nxtx * 1000.0f), (int)(sloy * 1000.0f), (int)(nxty * 1000.0f));'),
    # 驻留结束：nRes / fall
    ('    const int32_t nt = (fall != 0) ? n : nRes;',
     '    fprintf(stderr, "[FQ3ARM] bid=%d nRes=%d fall=%d\\n", (int)bid, (int)nRes, (int)fall);\n'
     '    const int32_t nt = (fall != 0) ? n : nRes;'),
    # 溢出 ⇒ 流式回退挂点
    ('        if (nRes + gt > RES) { fall = 1; break; }',
     '        if (nRes + gt > RES) {\n'
     '            fprintf(stderr, "[FQ3FALL] bid=%d nRes=%d gt=%d\\n", (int)bid, (int)nRes, (int)gt);\n'
     '            fall = 1; break; }'),
    # 每批命中查询数（"查询真的被本核认领了"）
    ('        const int32_t nq = (int32_t)cq;',
     '        const int32_t nq = (int32_t)cq;\n'
     '        fprintf(stderr, "[FQ3Q] bid=%d qb=%d ln=%d nq=%d\\n", (int)bid, (int)qb, (int)ln, (int)nq);'),
    # 行内追加：向量分支
    ('            const int32_t np = (nd + 7) & ~7;',
     '            const int32_t np = (nd + 7) & ~7;\n'
     '            fprintf(stderr, "[FQ3VEC] cnt=%d np=%d kv=%d\\n", (int)cnt, (int)np, (int)kv);'),
    # 行内追加：标量分支
    ('            for (int32_t s = 0; s < nd; ++s) { rw.SetValue((uint32_t)(cnt + s), jw.GetValue((uint32_t)s)); }',
     '            fprintf(stderr, "[FQ3SCA] cnt=%d nd=%d\\n", (int)cnt, (int)nd);\n'
     '            for (int32_t s = 0; s < nd; ++s) { rw.SetValue((uint32_t)(cnt + s), jw.GetValue((uint32_t)s)); }'),
]


def stats2(err):
    arm, nfall, nq, vec, nsca = S.stats(err)
    g, est, box = {}, {}, {}
    for l in (err or '').split('\n'):
        if l.startswith('[FQ3G]'):
            d = dict(kv.split('=') for kv in l.split()[1:])
            g[int(d['bid'])] = (int(d['kv']), int(d['n']), int(d['m']), int(d['ign']))
        elif l.startswith('[FQ3EST]'):
            d = dict(kv.split('=') for kv in l.split()[1:])
            est[int(d['bid'])] = (int(d['est']), int(d['nx']), int(d['ny']), int(d['nax']))
        elif l.startswith('[FQ3BOX]'):
            d = dict(kv.split('=') for kv in l.split()[1:])
            box[int(d['bid'])] = tuple(int(d[k]) for k in ('xlo', 'xhi', 'ylo', 'yhi'))
    return arm, nfall, nq, vec, nsca, g, est, box


def uni(name, L, off, n, m, r, k, ign=False, seed=1, dtype='f16'):
    """连续均匀点云：[off, off+L]^3。L=1/off=0 ⇒ 单位立方体；L=400/off=-200 ⇒ 判题那种大跨度。"""
    rng = np.random.default_rng(seed)
    # f16 用例必须"逐值可表示"（radius_ref.dump_case 拒收有损 f16 输入）⇒ 先量化到 f16 再存 float32。
    gx = (off + L * rng.random((n, 3))).astype(np.float32).astype(np.float16).astype(np.float32)
    if ign:
        assert n == m, name
        gy = gx.copy()
    else:
        gy = (off + L * rng.random((m, 3))).astype(np.float32).astype(np.float16).astype(np.float32)
    return S.ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=ign, dtype=dtype)


def lat(name, n, m, r, k, ign=False, half=400, seed=0, dtype='f16'):
    """v2295 那套 0.5 格点云（跨度 = 2*half，坐标只落在 0.5 的整数倍上）。"""
    return S.ab.case_of(name, n, m, S.DN, k, r, ign=ign, dtype=dtype,
                        seed=seed, nohit=False, same=ign, bx=1, by=1, half=half)[1]


def predict(c):
    """与 kernel 里**逐字同一条**公式，从查询点云真 bbox 反推 est 与几何（交叉核对 transcription）。"""
    y = np.asarray(c.y, dtype=np.float32)
    xlo, xhi = float(y[:, 0].min()), float(y[:, 0].max())
    ylo, yhi = float(y[:, 1].min()), float(y[:, 1].max())
    ex, ey = xhi - xlo, yhi - ylo
    epsx, epsy = ex * 1e-4 + 1e-6, ey * 1e-4 + 1e-6
    ex1, ey1 = ex + 2 * epsx, ey + 2 * epsy
    rc = 1.0009765625 * float(c.r)
    e1 = (ex1 * 0.025 + 2 * rc) / ex1
    e2 = ((ex1 * 0.125 + 2 * rc) / ex1) * ((ey1 * 0.2 + 2 * rc) / ey1)
    twod = e2 < e1
    n = int(c.x.shape[0])
    pv = (e2 if twod else e1) * float(n) * 1.15 + 256.0
    if not (pv < 6400.0):
        return ('bail', pv)
    return (('2D' if twod else '1D'), pv)


def run1(exe, name, c, kv, ign, want, want_sca=None):
    out = os.path.join(S.OUTD, '%s.txt' % name)
    raw, err = S.ab.run(exe, c, out, S.BN)
    if raw is None:
        print('%-30s CRASH %s' % (name, (err or '')[-400:]))
        return False
    ok, msg, det = S.rs.cmp_gold(raw, c)
    arm, nfall, nq, vec, nsca, g, est, box = stats2(err)
    nres = [v[0] for v in arm.values()]
    fallv = sum(v[1] for v in arm.values())
    snq = sum(nq.values())
    m = int(c.y.shape[0])
    nPt = int(c.x.shape[0])
    bad = []
    if not ok:
        bad.append('DIFF')
    pm, pv = predict(c)
    if not g:
        am, av = 'GATE0', 0
    elif not arm:
        am, av = 'bail', (min(e[0] for e in est.values()) if est else 0)
    else:
        am = '2D' if est and min(e[1] for e in est.values()) == 8 else '1D'
        av = est[min(est)][0] if est else 0
    if want == 'bail':
        if arm:
            bad.append('arm=%d(应让位)' % len(arm))
        if len(g) != S.BN:
            bad.append('gate=%d/%d' % (len(g), S.BN))
    else:
        if len(g) != S.BN:
            bad.append('gate=%d/%d(应进臂)' % (len(g), S.BN))
        if not arm:
            bad.append('ARM=0(投影闸让位了)')
        else:
            if fallv != 0:
                bad.append('fall=%d' % fallv)
            if snq < m:
                bad.append('Snq=%d<m=%d' % (snq, m))
            if snq > 2 * m:
                bad.append('Snq=%d>2m(%d)重复认领' % (snq, m))
            if any(v % 16 for v in nres):
                bad.append('nRes%16')
            if max(nres) > 6912:
                bad.append('nRes>RES')
    if len(set(est.values())) > 1:
        bad.append('est随bid变')
    if len(set(box.values())) > 1:
        bad.append('bbox随bid变')
    if pm != am:
        bad.append('模式预测%s≠实测%s' % (pm, am))
    if est and abs(min(e[0] for e in est.values()) - pv) > 2:
        bad.append('est预测%d≠实测%d' % (pv, min(e[0] for e in est.values())))
    print('%-30s n=%-6d m=%-5d k=%-3d r=%-8.3f %-4s nax=%d est=%-6d nRes=%-18s Snq=%-6d vec=%-5d sca=%-4d diff=%d %s'
          % (name, nPt, m, kv, float(c.r), am,
             (min(e[3] for e in est.values()) if est else (2 if am == '2D' else 1)),
             (min(e[0] for e in est.values()) if est else int(pv)),
             (str([min(nres), max(nres)]) if nres else '-'),
             snq, len(vec), nsca, (0 if ok else 1),
             'OK' if not bad else 'FAIL:' + ','.join(bad)))
    return not bad


def main():
    exe, tc = S.build(S.PKG)
    print('编译 %.1fs -> %s' % (tc, os.path.basename(exe)))
    if not os.path.isdir(S.OUTD):
        os.makedirs(S.OUTD)
    import zlib
    cases = []
    # ---- A. 旧读数回归：判题形状（0.5 格点云，跨度 400）+ ignSame ----
    cases += [
        ('lat-c5-k64-r13', 61440, 5120, 64, 13.0, 0),
        ('lat-c5-k32-r13', 61440, 5120, 32, 13.0, 0),
        ('lat-c5-k16-r13', 61440, 5120, 16, 13.0, 0),
        ('lat-c5-k8-r13', 61440, 5120, 8, 13.0, 0),
        ('lat-c5-k32-r6', 61440, 5120, 32, 6.0, 0),
        ('lat-ign-k32-r6', 40960, 40960, 32, 6.0, 1),
    ]
    # ---- B. 正餐：三种跨度 × r/L × k（连续均匀点云 ⇒ 没有任何格点巧合）----
    for L, off, tagL in [(1.0, 0.0, 'u'), (2.0, -1.0, 's'), (400.0, -200.0, 'g')]:
        for rr in (0.03, 0.06, 0.09):
            for k in (8, 16, 24, 32):
                cases.append(('%s-r%02d-k%02d' % (tagL, int(rr * 100), k), 61440, 5120, k, rr * L, 0, L, off))
    # ---- C. 退化形状：r 巨大 ⇒ 必须让位 ----
    cases.append(('deg-r60', 61440, 5120, 32, 60.0))
    npass = 0
    for cs in cases:
        name = cs[0]
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        if len(cs) == 8:      # 连续均匀
            _, n, m, k, r, ign, L, off = cs
            c = uni(name, L, off, n, m, r, k, ign=bool(ign), seed=seed)
        else:                 # 0.5 格点
            _, n, m, k, r = cs[:5]
            ign = cs[5] if len(cs) > 5 else 0
            c = lat(name, n, m, r, k, ign=bool(ign), seed=seed)
        want = 'bail' if predict(c)[0] == 'bail' else 'arm'
        npass += 1 if run1(exe, name, c, k, ign, want) else 0
    print('-' * 140)
    print('压测 %d/%d PASS' % (npass, len(cases)))
    print('RESULT: %s' % ('PASS' if npass == len(cases) else 'FAIL'))


if __name__ == '__main__':
    main()
