# -*- coding: utf-8 -*-
"""v2293-flat-idx-unblock 证据链：**两次构建**跑同一批用例。

  (1) 原样构建  —— 真回退在，diff 与 golden 对拍 ⇒ 正确性判据（唯一有效的 diff）。
  (2) 探针构建  —— 在臂里打包 [over, stg 位掩码, mxRes, mxPool, mxQ]（token 160）+ mxZv（161），
                   还原点改成空屏障 ⇒ 读出**每核真正进没进臂、哪个闸回退、容量占多少**。
       ⚠️ 探针把 `if (all) { return false; }` 换成 `(void)all;`（否则旗子会被父路径覆写），
          所以 `over>0` 的那几行 diff **不可读**（臂跳过该查询且没有回退兜底），只读 over/stg/mx*。

stg 位（出现过的"闸"）：
   1 候选(RCAP)截断   2 池(PP)截断        4 重对数守卫(zv>1)   8 子格查询数 > QCAP
  16 P3 查询块 > QCAP 32 截断后命中 < kk  64 查询 id 越界(tripwire)

编码 p = over*1e15 + stg*1e12 + mxRes*1e8 + mxPool*1e4 + mxQ

两种 fixture（判题 c4 = `FIXTURE_RECIPE.md [MEASURED] 均匀浮点云`）：
  * `float`   —— 连续均匀浮点(±200)：坐标重复概率 ~1e-10 ⇒ 每查询零距道应恒为 1（只自身）。
  * `lattice` —— 本仓 `ab2dt.cloud` 的 0.5 格点：n=24576 落在 160801 格位 ⇒ ~1.9e3 对重复坐标，
                 是重对数守卫的**反例**（zv>1 ⇒ 必须 over 回退）。

用法： python -B build/flat_ign.py [--n=24576] [--k=64] [--r=0.02,0.0243,0.05] [--kind=float,lattice]
"""
import hashlib
import io
import os
import sys

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2293-flat-idx-unblock'
P = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_ign')
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS
import ab2dt as ab

RS.OUTD = ISO

N = 24576
K = 64
RATIOS = [0.005, 0.01, 0.02, 0.0243, 0.05, 0.06, 0.075, 0.09, 0.10, 0.15]
KINDS = ['float', 'lattice', 'cluster']
NOGUARD = False
for _a in sys.argv[1:]:
    if _a.startswith('--n='):
        N = int(_a[4:])
    elif _a.startswith('--k='):
        K = int(_a[4:])
    elif _a.startswith('--r='):
        RATIOS = [float(x) for x in _a[4:].split(',')]
    elif _a.startswith('--kind='):
        KINDS = _a[7:].split(',')
    elif _a == '--noguard':
        NOGUARD = True

PATCH = [
    ('    bool over = false;',
     '    bool over = false;\n'
     '    int32_t mxRes = 0, mxPool = 0, mxQ = 0, stg = 0, mxZv = 0, nqt = 0;'),
    ('        if (nRes + got + 8 > RCAP) { resTrunc = true; break; }',
     '        if (nRes + got + 8 > RCAP) { stg |= 1; resTrunc = true; break; }'),
    ('    // ---------- P3: 查询归组到本核矩形',
     '    mxRes = nRes;\n    // ---------- P3: 查询归组到本核矩形'),
    ('        const bool trunc = resTrunc || poolTrunc;',
     '        if (nPool > mxPool) { mxPool = nPool; }\n'
     '        if (poolTrunc) { stg |= 2; }\n'
     '        const bool trunc = resTrunc || poolTrunc;'),
    ('                if (nPool + gc8 > PP) { poolTrunc = true; break; }',
     '                if (nPool + gc8 > PP) { if (nPool + gc8 > mxPool) { mxPool = nPool + gc8; }'
     ' stg |= 2; poolTrunc = true; break; }'),
    ('        if (nqc + got + 8 > QCAP) { break; }',
     '        if (nqc + got + 8 > QCAP) { break; }\n'
     '        if (got + 8 > QCAP) { stg |= 16; }'),
    #    ⚠️ `nqc` 是 **8 对齐后的道数**（每个 PBLK 块 ceil8(got)）⇒ ΣmxQ > m。
    #    真正的"每核查询数"必须用未对齐的 `nqt`（Σnqt == m 才是分区不变式）。
    ('            nqc = qEnd;',
     '            nqc = qEnd;\n            nqt += got;'),
    ('        if (over) { break; }',
     '        if (nqc > mxQ) { mxQ = nqc; }\n        if (over) { break; }'),
    ('        if (nqS > QCAP) { over = true; continue; }',
     '        if (nqS > QCAP) { stg |= 8; over = true; continue; }'),
    ('                if (qi < 0 || qi >= (int32_t)m) { over = true; continue; }',
     '                if (qi < 0 || qi >= (int32_t)m) { stg |= 64; over = true; continue; }'),
    ('                    if ((int32_t)zv > 1) { over = true; continue; }',
     '                    if ((int32_t)zv > mxZv) { mxZv = (int32_t)zv; }\n'
     '                    if ((int32_t)zv > 1) { stg |= 4; over = true; continue; }'),
    ('                if (trunc && nh < kk) { over = true; }',
     '                if (trunc && nh < kk) { stg |= 32; over = true; }'),
    ('    sv.SetValue((uint32_t)160, over ? (int64_t)1 : (int64_t)0);',
     '    sv.SetValue((uint32_t)160, (int64_t)(over ? 1 : 0) * 1000000000000000LL'
     ' + (int64_t)stg * 1000000000000LL + (int64_t)mxRes * 100000000LL'
     ' + (int64_t)mxPool * 10000LL + (int64_t)nqt);\n'
     '    sv.SetValue((uint32_t)161, (int64_t)mxZv);'),
    # ⚠️ 原码紧跟一句 `for (t = 1; t < 4; ++t) sv.SetValue(160 + t, 0)` ⇒ 会把 161 清零。
    #    探针只保留 t=2,3（我不用这两个槽），否则 mxZv 恒读 0（本节就是这么被抓出来的）。
    ('    for (int32_t t = 1; t < 4; ++t) { sv.SetValue((uint32_t)(160 + t), (int64_t)0); }',
     '    for (int32_t t = 2; t < 4; ++t) { sv.SetValue((uint32_t)(160 + t), (int64_t)0); }'),
    ('    if (all) { return false; }',
     '    (void)all;'),
    # 探针必需：原码投票后把 o0[0..160) 复原 ⇒ 旗子被抹掉。换成空屏障，diff 只看 [160,)。
    ('    if (bidI == 0) { DataCopy(gO0, sv, 160); }',
     '    PipeBarrier<PIPE_ALL>();'),
]


def mk_case(kind, n, r, ign, seed):
    if kind == 'lattice':
        return ab.case_of('ign-lat', n, n, 2, K, r, ign=ign, dtype='f32',
                          seed=seed, same=True, half=400)[1]
    rng = np.random.default_rng(seed)
    if kind == 'cluster':
        # 截断精确性的**靶向**用例：24568 点挤在 [-63,63]² ＋ 8 个钉角点把 bbox 撑到 ±200
        # ⇒ cw=50 / rh=80 而密度 ~10× ⇒ 角上那 4~6 个核的 nRes ≫ RCAP ⇒ **必截断**；
        # 同时 r=4/8 使每查询命中 h≈78/312 ≥ kk=64 ⇒ 截断后仍够 K ⇒ 不触发 `nh<kk` 守卫
        # ⇒ 臂带截断跑完、不 over ⇒ 这一行 diff 就是"前缀截断=first-K"的真证据。
        g = np.empty((n, 2), dtype=np.float32)
        g[:n - 8] = rng.uniform(-63.0, 63.0, size=(n - 8, 2)).astype(np.float32)
        g[n - 8:] = np.array([[-200, -200], [200, 200], [-200, 200], [200, -200],
                              [-199, -199], [199, 199], [-199, 199], [199, -199]],
                             dtype=np.float32)
        return ab.REF._mk_case(g, g.copy(), r, K, [0, n], [0, n], ignore_same=ign, dtype='f32')
    g = rng.uniform(-200.0, 200.0, size=(n, 2)).astype(np.float32)
    return ab.REF._mk_case(g, g.copy(), r, K, [0, n], [0, n], ignore_same=ign, dtype='f32')


def run_plain(exe, cases):
    """原样构建：真回退在 ⇒ 返回 {key: (csrok, ndiff)}。"""
    out = {}
    for key, c in cases:
        f = os.path.join(ISO, 'p_%s.txt' % key)
        raw, err = ab.run(exe, c, f, 40)
        if raw is None:
            out[key] = (0, -2)
            continue
        st = RS.parse_all(err or '')
        v = np.array([int(t) for t in raw.split()[1:]], dtype=np.int64)
        g = ab.REF.golden(c, RS.cell_name(c)).reshape(-1)
        nd = int(np.count_nonzero(v != g)) if v.size == g.size else -1
        out[key] = (st.get('csrok', 0), nd)
    return out


F = np.float32
RAW = {}


def bbox(x, n):
    """kernel P1 的 8 块抽样 bbox（每块 16 点对齐切片）。"""
    mnx = mny = F(3.4e38)
    mxx = mxy = F(-3.4e38)
    for b8 in range(8):
        st = ((n * b8) // 8) & ~15
        if st + 16 > n:
            st = (n - 16) if n >= 16 else 0
        w = x[st:st + 16]
        mnx = min(mnx, F(w[:, 0].min()))
        mxx = max(mxx, F(w[:, 0].max()))
        mny = min(mny, F(w[:, 1].min()))
        mxy = max(mxy, F(w[:, 1].max()))
    return F(mnx), F(mny), F(mxx), F(mxy)


def census(c, r):
    """逐核复刻 bbox -> 40 格 -> 子格，返回 (nRes, nPool, nq) 三个 40 长数组。"""
    x = np.asarray(c.x, dtype=np.float32)
    y = np.asarray(c.y, dtype=np.float32)
    n = x.shape[0]
    r = F(r)
    mnx, mny, mxx, mxy = bbox(x, n)
    spx, spy = F(mxx - mnx), F(mxy - mny)
    cw = max(F(spx * F(0.125)), r)
    rh = max(F(spy * F(0.2)), r)
    sw, sh = F(cw * F(0.125)), F(rh * F(0.2))
    BIG = F(3.0e38)
    nRes = np.zeros(40, dtype=np.int64)
    nPool = np.zeros(40, dtype=np.int64)
    nq = np.zeros(40, dtype=np.int64)
    for bid in range(40):
        col, rw = bid & 7, bid >> 3
        X0 = F(mnx + cw * F(col)); X1 = F(X0 + cw)
        Y0 = F(mny + rh * F(rw)); Y1 = F(Y0 + rh)
        qx0 = np.float32(-BIG) if col == 0 else X0
        qx1 = BIG if col == 7 else X1
        qy0 = np.float32(-BIG) if rw == 0 else Y0
        qy1 = BIG if rw == 4 else Y1
        px0 = np.float32(-BIG) if col == 0 else F(X0 - r)
        px1 = BIG if col == 7 else F(X1 + r)
        py0 = np.float32(-BIG) if rw == 0 else F(Y0 - r)
        py1 = BIG if rw == 4 else F(Y1 + r)
        mres = (x[:, 0] >= px0) & (x[:, 0] <= px1) & (x[:, 1] >= py0) & (x[:, 1] <= py1)
        nRes[bid] = int(mres.sum())
        nq[bid] = int(((y[:, 0] >= qx0) & (y[:, 0] < qx1)
                       & (y[:, 1] >= qy0) & (y[:, 1] < qy1)).sum())
        xs = x[mres, 0]; ys = x[mres, 1]
        mx = 0
        for s in range(40):
            scx, scy = s & 7, s >> 3
            cx0 = np.float32(-BIG) if scx == 0 else F(X0 + sw * F(scx))
            cx1 = BIG if scx == 7 else F(X0 + sw * F(scx + 1))
            cy0 = np.float32(-BIG) if scy == 0 else F(Y0 + sh * F(scy))
            cy1 = BIG if scy == 4 else F(Y0 + sh * F(scy + 1))
            bx0 = max(F(cx0 - r), px0); bx1 = min(F(cx1 + r), px1)
            by0 = max(F(cy0 - r), py0); by1 = min(F(cy1 + r), py1)
            cnt = int(((xs >= bx0) & (xs <= bx1) & (ys >= by0) & (ys <= by1)).sum())
            if cnt > mx:
                mx = cnt
        nPool[bid] = mx
    return nRes, nPool, nq


def run_probe(exe, cases):
    """探针构建：返回 {key: (ovr, stg_hist, mxRes, mxRes_mean, mxPool, mxPool_mean, mxQ, mxZv)}。"""
    out = {}
    for key, c in cases:
        f = os.path.join(ISO, 'q_%s.txt' % key)
        raw, err = ab.run(exe, c, f, 40)
        if raw is None:
            out[key] = None
            continue
        parts = raw.split()[1:]
        pk = [int(parts[b * 4]) for b in range(40)]
        zv = [int(parts[b * 4 + 1]) for b in range(40)]
        RAW[key] = (pk, zv)
        ovr = sum(p // 10 ** 15 for p in pk)
        stg = [(p // 10 ** 12) % 1000 for p in pk]
        mr = [(p // 10 ** 8) % 10 ** 4 for p in pk]
        mp = [(p // 10 ** 4) % 10 ** 4 for p in pk]
        mq = [p % 10 ** 4 for p in pk]
        hist = {}
        for s in stg:
            if s:
                hist[s] = hist.get(s, 0) + 1
        out[key] = (ovr, hist, max(mr), float(np.mean(mr)), max(mp), float(np.mean(mp)),
                    max(mq), max(zv))
    return out


def main():
    cases = []
    for kind in KINDS:
        for ign in (True, False):
            for ratio in RATIOS:
                r = float(np.float32(ratio * 400.0))
                seed = 4000 + int(round(ratio * 100000)) + (7 if ign else 0)
                key = '%s_%d_%05d' % (kind, int(ign), int(round(ratio * 100000)))
                c = mk_case(kind, N, r, ign, seed)
                cases.append((key, c))
    print('cases %d  n=%d k=%d ratios=%s' % (len(cases), N, K, RATIOS))

    plain_exe, t1 = RS.build_exe(PKG, '_plain')
    print('plain build %.2fs' % t1)
    plain = run_plain(plain_exe, cases)

    orig = io.open(P, encoding='utf-8', newline='').read()
    md5 = hashlib.md5(orig.encode('utf-8')).hexdigest()
    print('orig md5', md5)
    probe = {}
    try:
        pat = orig
        for old, new in PATCH:
            c = pat.count(old)
            assert c == 1, 'anchor %r hit %d' % (old[:60], c)
            pat = pat.replace(old, new, 1)
        assert '\r' not in pat
        io.open(P, 'w', encoding='utf-8', newline='\n').write(pat)
        pexe, t2 = RS.build_exe(PKG, '_ignprobe')
        print('probe build %.2fs' % t2)
        probe = run_probe(pexe, cases)
    finally:
        io.open(P, 'w', encoding='utf-8', newline='\n').write(orig)
        b = io.open(P, 'rb').read()
        print('restored %d B md5 %s  %s' % (
            len(b), hashlib.md5(b).hexdigest(),
            'IDENTICAL' if hashlib.md5(b).hexdigest() == md5 else 'MISMATCH!!'))

    print('-' * 128)
    print('%-8s %-7s %-4s %-4s %-5s %-16s %-15s %-6s %-5s %-26s %s' % (
        'kind', 'r', 'ign', 'ovr', 'csrok', 'mxRes max/mean', 'mxPool max/mean', 'nq(core max)',
        'mxZv', 'stg(回退闸) 分布', 'diff_real'))
    nfail = 0
    for key, c in cases:
        kind, ign, _ = key.split('_')
        r = float(np.float32(int(_) / 100000.0 * 400.0))
        csrok, nd = plain[key]
        p = probe.get(key)
        ok = (nd == 0)
        if not ok:
            nfail += 1
        if p is None:
            print('%-8s %-7.2f %-4s %-4s %-5d PROBE CRASH %s' % (
                kind, r, ign, '-', csrok, 'PASS' if ok else 'FAIL diff=%d' % nd))
            continue
        ovr, hist, mrx, mrm, mpx, mpm, mq, mzv = p
        print('%-8s %-7.2f %-4s %-4d %-5d %4d/%-11.0f %4d/%-10.0f %-6d %-5d %-26s %s' % (
            kind, r, ign, ovr, csrok, mrx, mrm, mpx, mpm, mq, mzv,
            str(sorted(hist.items())), 'PASS' if ok else 'FAIL diff=%d' % nd))
    print('RESULT:', 'PASS' if nfail == 0 else 'FAIL %d' % nfail)

    # ---- 反证实验：去掉 C（zv>1 守卫）以后，点阵类输入会不会错 ----------------------
    if NOGUARD:
        key = 'lattice_1_00500'
        c = dict(cases)[key]
        try:
            pat = orig.replace('if ((int32_t)zv > 1) { over = true; continue; }',
                               'if (false) { over = true; continue; }', 1)
            assert pat != orig and '\r' not in pat
            io.open(P, 'w', encoding='utf-8', newline='\n').write(pat)
            nexe, t3 = RS.build_exe(PKG, '_noguard')
            csrok, nd = run_plain(nexe, [(key, c)])[key]
            print('-' * 128)
            print('反证（去掉 C 的 zv>1 守卫，其余逐字节同本包）  lane 点阵 ign=1 r=2.00  '
                  'csrok=%d  diff=%d  ⇒ %s' % (csrok, nd, '错（C 必需）' if nd else '仍对（C 可去）'))
        finally:
            io.open(P, 'w', encoding='utf-8', newline='\n').write(orig)
            b = io.open(P, 'rb').read()
            print('restored %d B md5 %s  %s' % (
                len(b), hashlib.md5(b).hexdigest(),
                'IDENTICAL' if hashlib.md5(b).hexdigest() == md5 else 'MISMATCH!!'))

    # ---- AGENTS ⑳：依赖每核工作量的分支必须给「每核 ok + Σnq == m」----------------
    pc = 'float_1_02430'
    if pc in RAW:
        c = dict(cases)[pc]
        r = float(np.float32(0.0243 * 400.0))
        nRes, nPool, nq = census(c, r)
        pk, zv = RAW[pc]
        ovr = [p // 10 ** 15 for p in pk]
        mr = [(p // 10 ** 8) % 10 ** 4 for p in pk]
        mp = [(p // 10 ** 4) % 10 ** 4 for p in pk]
        mq = [p % 10 ** 4 for p in pk]
        stg = [(p // 10 ** 12) % 1000 for p in pk]
        print('-' * 128)
        print('per-core  float ign=1 r=%.2f (c4 形状 r/span=0.0243)  '
              'ok=1 核数 %d/40   Σnq(实测) %d   m %d   Σnq(复刻) %d'
              % (r, sum(1 for o in ovr if o == 0), sum(mq), int(len(c.y)), int(nq.sum())))
        print('bid  ' + ' '.join('%5d' % b for b in range(20)))
        print('nq   ' + ' '.join('%5d' % v for v in nq[:20]))
        print('mxQ  ' + ' '.join('%5d' % v for v in mq[:20]))
        print('nRes ' + ' '.join('%5d' % v for v in nRes[:20]))
        print('mxRs ' + ' '.join('%5d' % v for v in mr[:20]))
        print('nPol ' + ' '.join('%5d' % v for v in nPool[:20]))
        print('mxPl ' + ' '.join('%5d' % v for v in mp[:20]))
        print('zv   ' + ' '.join('%5d' % v for v in zv[:20]))
        print('stg  ' + ' '.join('%5d' % v for v in stg[:20]))
        print('bid  ' + ' '.join('%5d' % b for b in range(20, 40)))
        print('nq   ' + ' '.join('%5d' % v for v in nq[20:]))
        print('mxQ  ' + ' '.join('%5d' % v for v in mq[20:]))
        print('nRes ' + ' '.join('%5d' % v for v in nRes[20:]))
        print('mxRs ' + ' '.join('%5d' % v for v in mr[20:]))
        print('nPol ' + ' '.join('%5d' % v for v in nPool[20:]))
        print('mxPl ' + ' '.join('%5d' % v for v in mp[20:]))
        print('zv   ' + ' '.join('%5d' % v for v in zv[20:]))
        print('stg  ' + ' '.join('%5d' % v for v in stg[20:]))


if __name__ == '__main__':
    main()
