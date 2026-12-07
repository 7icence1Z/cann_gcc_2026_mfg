# -*- coding: utf-8 -*-
"""`v2302-flat-idx-dynnb` 的 **每核入口证据**（AGENTS §9 ⑳ 要求的那一份）。

`v2302_ign.py` 只证语义（`ndiff == 0`）；`csrok` **不能**当"臂进没进"的证据（它是
`RadiusGlobalCSR` 的返回值，`RadiusFlatIdx2` 返回 false 它照样是 true）。本脚本用
**插桩构建**直接读 40 个核各自的

    token160 = over*1e15 + stg*1e12 + mxPool*1e9 + mxQ*1e6 + nqt

  over    该核是否置了"整臂回退"旗（0 = 该核真的把本批算完了）
  stg     回退闸位掩码：1 候选 RCAP 截断 / 2 池 PP 截断 / 4 (留空，v2302 已无 zv 闸)
                       8 子格查询数 > QCAP / 16 P3 查询块 > QCAP / 32 截断后命中 < kk / 64 查询 id 越界
  mxPool  该核见到的最大池宽（`nPool`）—— 决定 `pw`
  mxQ     该核子格里最大查询数（`nqS`）
  nqt     该核分到的**未对齐**查询数 ⇒ 不变式：**Σnqt == m**

判据：
  (a) 40 个核 `over == 0`（否则整臂投票退出、新代码等于零覆盖）；
  (b) `Σnqt == m`（分区不变式，同时证明 token 不是残留值——它要求 40 个核都真写了）；
  (c) 同一批用例在 `ndiff == 0`（臂的输出就是 golden）；
  (d) **阳性对照**：把 `pw` 砸到 8（比任何池都窄）后 `ndiff` 必须 > 0 ⇒ 证明"臂确实在执行"，
      而不是靠父路径兜住的。

探针构建会临时复制出一个 `ops/radius/v2302f-probe` 包，跑完在 `finally` 里删除（包外不留痕）。

用法：`python -X utf8 -B build/v2302_flatprobe.py [--r=0.02,0.05,0.126]`
"""
import hashlib
import io
import os
import shutil
import sys

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2302-flat-idx-dynnb'
TMP = 'v2302f-probe'
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_v2302f')
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS          # noqa: E402
import ab2dt as ab              # noqa: E402

RS.OUTD = ISO

N = 24576
M = 20000
K = 64
RATIOS = [0.05]
for _a in sys.argv[1:]:
    if _a.startswith('--n='):
        N = int(_a[4:])
    elif _a.startswith('--m='):
        M = int(_a[4:])
    elif _a.startswith('--r='):
        RATIOS = [float(x) for x in _a[4:].split(',')]

SRC = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
DST = os.path.join(ROOT, 'ops', 'radius', TMP, 'op_kernel', 'radius.cpp')

PATCH = [
    ('    bool over = false;   // 逐核溢出标记：只置位，末尾 40 核投票，绝不单独 return false',
     '    bool over = false;   // 逐核溢出标记：只置位，末尾 40 核投票，绝不单独 return false\n'
     '    int32_t mxRes = 0, mxPool = 0, mxQ = 0, stg = 0, nqt = 0;'),
    ('        if (nRes + got + 8 > RCAP) { resTrunc = true; break; }',
     '        if (nRes + got + 8 > RCAP) { stg |= 1; resTrunc = true; break; }'),
    ('    // ---------- P3: 查询归组到本核矩形',
     '    mxRes = nRes;\n    // ---------- P3: 查询归组到本核矩形'),
    ('        if (nPool + gc8 > PP) { poolTrunc = true; break; }',
     '        if (nPool + gc8 > PP) { stg |= 2; if (nPool + gc8 > mxPool) { mxPool = nPool + gc8; }'
     ' poolTrunc = true; break; }'),
    ('        const bool trunc = resTrunc || poolTrunc;',
     '        if (nPool > mxPool) { mxPool = nPool; }\n'
     '        const bool trunc = resTrunc || poolTrunc;'),
    ('        if (nqc + got + 8 > QCAP) { break; }',
     '        if (nqc + got + 8 > QCAP) { stg |= 16; break; }'),
    ('            nqc = qEnd;',
     '            nqc = qEnd;\n            nqt += got;'),
    ('        if (nqS > QCAP) { over = true; continue; }',
     '        if (nqS > QCAP) { stg |= 8; over = true; continue; }'),
    ('        if (nqS == 0) { continue; }',
     '        if (nqS > mxQ) { mxQ = nqS; }\n        if (nqS == 0) { continue; }'),
    ('                if (qi < 0 || qi >= (int32_t)m) { over = true; continue; }',
     '                if (qi < 0 || qi >= (int32_t)m) { stg |= 64; over = true; continue; }'),
    ('                if (trunc && nh < kk) { over = true; }',
     '                if (trunc && nh < kk) { stg |= 32; over = true; }'),
    ('    sv.SetValue((uint32_t)160, over ? (int64_t)1 : (int64_t)0);',
     '    sv.SetValue((uint32_t)160, (int64_t)(over ? 1 : 0) * 1000000000000000LL\n'
     '        + (int64_t)stg * 1000000000000LL + (int64_t)mxPool * 1000000000LL\n'
     '        + (int64_t)mxQ * 1000000LL + (int64_t)nqt);'),
    # 探针把"整臂回退"改成"只置旗"：否则 40 核投票会把旗子抹掉、输出也会被父路径重写。
    ('    if (all) { return false; }',
     '    (void)all;'),
    # 原码投票后把 `o0[0..160)` 复原（旗子就没了）⇒ 换成空屏障，旗子留在 o0 头部，
    # 输出数据整体后移 160 个 int64（对拍时跳过）。
    ('    if (bidI == 0) { DataCopy(gO0, sv, 160); }',
     '    PipeBarrier<PIPE_ALL>();'),
]

# 阳性对照：把池宽砸到 8（比任何真实池都窄 ⇒ 向量路径一定算错）
THPATCH = [
    ('        if (nbMax < 1) { nbMax = 1; }\n',
     '        if (nbMax < 1) { nbMax = 1; }\n        pw = 8; nbMax = 8;\n'),
]


def mk_case(kind, n, m, r, ign, seed=7):
    rng = np.random.default_rng(seed)
    if kind == 'lattice':
        return ab.case_of('ign-lat', n, n, 2, K, r, ign=ign, dtype='f32',
                          seed=seed, same=True, half=400)[1]
    if kind == 'dup':
        base = rng.uniform(-200.0, 200.0, size=(n // 2, 2)).astype(np.float32)
        g = np.concatenate([base, base], axis=0)
        return ab.REF._mk_case(g, g.copy(), r, K, [0, g.shape[0]], [0, g.shape[0]],
                               ignore_same=ign, dtype='f32')
    if kind == 'diffmn':
        gx = rng.uniform(-200.0, 200.0, size=(m, 2)).astype(np.float32)
        gy = rng.uniform(-200.0, 200.0, size=(n, 2)).astype(np.float32)
        return ab.REF._mk_case(gx, gy, r, K, [0, m], [0, n], ignore_same=ign, dtype='f32')
    g = rng.uniform(-200.0, 200.0, size=(n, 2)).astype(np.float32)
    return ab.REF._mk_case(g, g.copy(), r, K, [0, n], [0, n], ignore_same=ign, dtype='f32')


def run_one(exe, c, key, skip=160):
    f = os.path.join(ISO, 'q_%s.txt' % key)
    raw, err = ab.run(exe, c, f, 40)
    if raw is None:
        return None
    parts = [int(t) for t in raw.split()[1:]]
    pk = [parts[b * 4] for b in range(40)]
    #   探针让 40 核把 token 写进 `o0[0..160)`（40 份 × 4 int64）且**不复原**
    #   ⇒ 对拍必须整体跳过前 160 槽（golden 同步跳）。
    data = np.array(parts[skip:], dtype=np.int64)
    gg = ab.REF.golden(c, RS.cell_name(c)).reshape(-1)[skip:]
    nd = int(np.count_nonzero(data != gg)) if data.size == gg.size else -9
    return pk, nd


def main():
    cases = []
    for kind in ('float', 'diffmn', 'dup'):
        for ign in (0, 1):
            for r in RATIOS:
                n = N
                m = M if kind == 'diffmn' else N
                key = '%s_%d_%g' % (kind, ign, r)
                cases.append((key, kind, m, n, r, ign, mk_case(kind, n, m, r, ign)))
    cases.append(('lattice_1_0.05', 'lattice', N, N, 0.05, 1, mk_case('lattice', N, N, 0.05, 1)))

    orig = io.open(SRC, encoding='utf-8', newline='').read()
    print('源包 md5 = %s' % hashlib.md5(orig.encode('utf-8')).hexdigest())
    okall = True
    try:
        shutil.copytree(os.path.join(ROOT, 'ops', 'radius', PKG),
                        os.path.join(ROOT, 'ops', 'radius', TMP))
        txt = orig
        for old, new in PATCH:
            assert txt.count(old) == 1, '锚点不唯一/不存在(%d): %s' % (txt.count(old), old[:60])
            txt = txt.replace(old, new)
        io.open(DST, 'w', encoding='utf-8', newline='\n').write(txt)
        exe, dt = RS.build_exe(TMP, '_v2302fprobe')
        print('探针构建 %.2fs' % dt)
        print('%-20s %-13s %6s %5s %6s %6s %5s  %s'
              % ('case', 'pts/q', 'Σnqt', 'nOver', 'mxPool', 'mxQ', 'stg', 'ndiff'))
        for key, kind, m, n, r, ign, c in cases:
            got = run_one(exe, c, key)
            if got is None:
                print('%-20s RAW-None' % key)
                okall = False
                continue
            pk, nd = got
            px = np.asarray(c.ptr_x, dtype=np.int64).reshape(-1)
            py = np.asarray(c.ptr_y, dtype=np.int64).reshape(-1)
            pts, qry = int(px[-1] - px[0]), int(py[-1] - py[0])   # golden: x=n(点), y=m(查询)
            ovr = [p // 10 ** 15 for p in pk]
            stg = [(p // 10 ** 12) % 1000 for p in pk]
            mpl = [(p // 10 ** 9) % 1000 for p in pk]
            mq = [(p // 10 ** 6) % 1000 for p in pk]
            nqt = [p % 10 ** 6 for p in pk]
            sno = sum(ovr)
            snt = sum(nqt)
            hist = {}
            for s in stg:
                if s:
                    hist[s] = hist.get(s, 0) + 1
            good = (sno == 0 and snt == qry and nd == 0)
            okall = okall and good
            print('%-20s %5d/%-7d %6d %5d %6d %6d %5s  %6d %s'
                  % (key, pts, qry, snt, sno, max(mpl), max(mq),
                     (hist if hist else '-'), nd, 'OK' if good else 'BAD'))
        # ---- 阳性对照：pw 砸到 8 ⇒ 必须算错（证明臂在执行，不是被父路径兜住）----
        txt2 = io.open(DST, encoding='utf-8', newline='').read()
        for old, new in THPATCH:
            assert txt2.count(old) == 1, 'TH 锚点不唯一(%d): %s' % (txt2.count(old), old[:60])
            txt2 = txt2.replace(old, new)
        io.open(DST, 'w', encoding='utf-8', newline='\n').write(txt2)
        exe2, dt2 = RS.build_exe(TMP, '_v2302fprobeth')
        print('阈值破坏构建 %.2fs（pw 强制 8）' % dt2)
        seen = 0
        for key, kind, m, n, r, ign, c in cases:
            got = run_one(exe2, c, key + '_th')
            if got is None:
                continue
            pk, nd = got
            bad = (nd != 0)
            seen += 1
            print('%-20s TH8 ndiff=%6d  %s' % (key, nd, 'DESTROYED(臂确实在跑)' if bad else '*** 未被破坏 ***'))
            if not bad:
                okall = False
        if seen == 0:
            okall = False
    finally:
        p = os.path.join(ROOT, 'ops', 'radius', TMP)
        if os.path.isdir(p):
            shutil.rmtree(p)
        print('临时包已删除: exists=%s' % os.path.isdir(p))
    print('-' * 96)
    print('RESULT: ' + ('PASS' if okall else 'FAIL'))
    return 0 if okall else 1


if __name__ == '__main__':
    sys.exit(main())
