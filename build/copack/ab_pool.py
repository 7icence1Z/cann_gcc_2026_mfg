# -*- coding: utf-8 -*-
"""build/copack/ab_pool.py —— `RadiusSortPoolG` 合发前后，**Process 级 40 核**发射计数 A/B。

A = `v2571-yub`（父包，逐字节），B = `v2587-copack`（本包）。
只读两个包；只写 `build/copack/_pkgA|_pkgB` 与 `build/.../_tu` 临时件。

口径（与 `build/c4arm/C4ARM_AB.md` 完全一致，不另立）：
  * `vec` = 向量指令发射条数（`Muls/Adds/Maxs/Sub/Add/CompareScalar/Cast/GatherMask`…，每次 1 条）
  * `bar` = `PipeBarrier<>` 道数
  * `gath`= `Gather` 次数（**不计入 `vec`**，历史口径不动）
  * `pool`= `RadiusSortPoolG` 被调用次数（本脚本注入，`__atomic_fetch_add`）
  * 另报 `vec/gath/bar` 的**每查询**值 = 总数 / m（Σnq==m 已由 real_shape 闸校验）
  没有 cycle 模型、没有 µs：本台只能报"发射了多少条"，不能报时间。

用法: python -X utf8 -B build/copack/ab_pool.py [--rhos=6.0,2.0,0.126]
"""
import hashlib
import io
import os
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'c4arm'))

import ab2dt as ab          # noqa: E402
import run_suite as rs      # noqa: E402
import ab_c4arm as C4       # noqa: E402

PARENT = 'v2571-yub'
MINE = 'v2587-copack'
BN = 40
OUTD = rs.OUTD

CALL_ANCHOR = 'if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }'
CALL_NEW = ('if (spOK && (!useHalo)) { '
            '__atomic_fetch_add(&g_cp_pool, 1LL, __ATOMIC_RELAXED); '
            'RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }')

CP_DECL = ('static long long g_cp_pool = 0;\n'
           'static long long g_cp_in = 0, g_cp_bv = 0, g_cp_ball = 0;\n')
CP_DUMP = ('\nnamespace { struct CpDump { ~CpDump() {\n'
           '    fprintf(stderr, "CP pool=%lld in=%lld bv=%lld ball=%lld\\n",\n'
           '        g_cp_pool, g_cp_in, g_cp_bv, g_cp_ball);\n'
           '} } g_cp_dump; }\n')

CASES = [
    # name, n, m, d, k, r, dtype  (r 由命令行覆盖)
    ('c4-n24025-m7585-k64-f32', 24025, 7585, 2, 64, 6.0, 'f32'),
    ('c6-n5184-m15232-k17-f32', 5184, 15232, 2, 17, 6.0, 'f32'),
    ('c6-n4096-m15232-k31-f32', 4096, 15232, 2, 31, 6.0, 'f32'),
]


def copy_pkg(name, dst):
    src = os.path.join(ROOT, 'ops', 'radius', name)
    if os.path.isdir(dst):
        import shutil
        shutil.rmtree(dst)
    import shutil
    shutil.copytree(src, dst)
    f = os.path.join(dst, 'op_kernel', 'radius.cpp')
    txt = io.open(f, encoding='utf-8').read()
    assert txt.count(CALL_ANCHOR) == 1, 'call 锚点命中 %d' % txt.count(CALL_ANCHOR)
    txt = txt.replace(CALL_ANCHOR, CALL_NEW)
    sig = 'const LocalTensor<int32_t> &off8) {'
    assert txt.count(sig) == 1, 'pool 函数签名命中 %d' % txt.count(sig)
    txt = txt.replace(sig, sig + ' __atomic_fetch_add(&g_cp_in, 1LL, __ATOMIC_RELAXED);')
    b0 = txt.index('inline void RadiusSortPoolG')
    b1 = txt.index('int32_t RadiusSortCalib', b0)
    body = txt[b0:b1]
    nv = body.count('PipeBarrier<PIPE_V>();')
    na = body.count('PipeBarrier<PIPE_ALL>();')
    body = body.replace('PipeBarrier<PIPE_V>();',
                        '{ __atomic_fetch_add(&g_cp_bv, 1LL, __ATOMIC_RELAXED); PipeBarrier<PIPE_V>(); }')
    body = body.replace('PipeBarrier<PIPE_ALL>();',
                        '{ __atomic_fetch_add(&g_cp_ball, 1LL, __ATOMIC_RELAXED); PipeBarrier<PIPE_ALL>(); }')
    txt = txt[:b0] + body + txt[b1:]
    print('   [%s] 函数体静态屏障: V=%d ALL=%d' % (os.path.basename(dst), nv, na))
    io.open(f, 'w', encoding='utf-8', newline='\n').write(txt)
    return dst


def assemble2(pkgdir, tag):
    src = io.open(os.path.join(pkgdir, 'op_kernel', 'radius.cpp'), encoding='utf-8').read()
    core = ab.SIM.extract_core(os.path.join(pkgdir, 'op_kernel', 'radius.cpp'))
    for old, new in C4.ARM_INJ:
        assert core.count(old) == 1, '臂计数锚点命中 %d: %s' % (core.count(old), old[:60])
        core = core.replace(old, new)
    i = src.index('struct DevSyncAll {')
    j = src.index('template <typename DT_X, bool SMALL_US, bool USE_CSR>\n__global__')
    tail = src[i:j]
    tiling = io.open(os.path.join(pkgdir, 'op_kernel', 'radius_tiling.h'), encoding='utf-8').read()
    tiling = '\n'.join(l for l in tiling.split('\n')
                       if not l.startswith('#pragma') and not l.startswith('#include'))
    drv = io.open(os.path.join(HERE, '..', 'c4arm', 'drv_process.cpp'), encoding='utf-8').read()
    parts = [
        '// auto (build/copack/ab_pool.py) pkg=%s tag=%s' % (pkgdir, tag),
        '#include <thread>', '#include <mutex>', '#include <condition_variable>',
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        '#define GM_ADDR void*',
        '#define V2202_SHIM_INLINED 1',
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        C4.C4_DECL, CP_DECL,
        C4.patch_shim_atomic(rs.SHIMBASE),
        rs.SHIMTXT,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        tiling,
        core,
        tail,
        drv,
        CP_DUMP,
    ]
    tu = os.path.join(OUTD, '_pool_%s.cpp' % tag)
    exe = os.path.join(OUTD, '_pool_%s.exe' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    import subprocess
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile failed: %s (%s)' % (tag, pkgdir))
    return exe, dt


def parse_cp(err):
    d = C4.parse_all(err)
    for ln in (err or '').split('\n'):
        if ln.startswith('CP '):
            for it in ln[3:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        d[kv[0]] = int(kv[1])
                    except ValueError:
                        pass
    return d


def main(argv):
    rhos = [6.0]
    for a_ in argv:
        if a_.startswith('--rhos='):
            rhos = [float(x) for x in a_.split('=', 1)[1].split(',')]
    A = copy_pkg(PARENT, os.path.join(HERE, '_pkgA'))
    B = copy_pkg(MINE, os.path.join(HERE, '_pkgB'))
    ka = io.open(os.path.join(A, 'op_kernel', 'radius.cpp'), 'rb').read()
    kb = io.open(os.path.join(B, 'op_kernel', 'radius.cpp'), 'rb').read()
    kp = io.open(os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp'), 'rb').read()
    print('== ab_pool  A=%s  B=%s  bn=%d' % (PARENT, MINE, BN))
    print('   A(call 注桩后) 与父包原文差 %+d B（应 = 注桩长度）; B 与 A 差 %+d B'
          % (len(ka) - len(kp), len(kb) - len(ka)))
    exes = {}
    for tag, pkg in (('A', A), ('B', B)):
        exe, sec = assemble2(pkg, tag)
        exes[tag] = exe
        print('   [%s] 编译 %.1f s' % (tag, sec))
    res = {}
    for (name, n, m, d, k, r0, dt) in CASES:
        for r in rhos:
            key = (name, r)
            row = {}
            for tag in ('A', 'B'):
                case = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt,
                                  seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                                  nohit=False, same=False, bx=1, by=1, half=400)[1]
                out = os.path.join(OUTD, '_pool_%s.txt' % tag)
                raw, err = ab.run(exes[tag], case, out, BN)
                if raw is None:
                    row[tag] = None
                    print('   [%s] CRASH %s' % (tag, (err or '')[-200:]))
                    continue
                okg, msg, det = rs.cmp_gold(raw, case)
                okc, bad = C4.per_core_ok(raw, case, BN)
                st = parse_cp(err)
                row[tag] = (okg, okc, st)
            res[key] = row
    print('=' * 118)
    hdr = ('%-28s %4s %-4s %-6s | %9s %9s %7s | %7s %7s %6s | %6s'
           % ('case', 'r', 'ok', 'ok/40', 'vec', 'vec/q', 'Δvec/q',
              'bar', 'gath', 'pool', 'pool/q'))
    print(hdr)
    for key in res:
        name, r = key
        a, b = res[key].get('A'), res[key].get('B')
        if not a or not b:
            continue
        m = 7585 if name.startswith('c4') else 15232
        okg = b[0]
        stra, strb = a[2], b[2]
        va, vb = stra.get('vec', 0), strb.get('vec', 0)
        ba, bb = stra.get('bar', 0), strb.get('bar', 0)
        ga, gb = stra.get('gath', 0), strb.get('gath', 0)
        pb = strb.get('pool', 0)
        print('%-28s %4.2f %-4s %-6s | %9d %9d %7.3f | %7d %7d %6d | %6.3f'
              % (name, r, 'PASS' if okg else 'FAIL', '%d/40' % b[1],
                 vb, vb / float(m), (va - vb) / float(m), bb, gb, pb, (pb / float(m))))
        print('        A: vec=%d vec/q=%.3f bar=%d bar/q=%.3f gath=%d pool=%d/%d'
              % (va, va / float(m), ba, ba / float(m), ga,
                 stra.get('pool', 0), m))
        print('        B: vec=%d vec/q=%.3f bar=%d bar/q=%.3f gath=%d pool=%d/%d'
              % (vb, vb / float(m), bb, bb / float(m), gb, pb, m))
        print('        Δ(A-B): vec=%+d (%.3f/q)  bar=%+d (%.3f/q)  gath=%+d'
              '  每 pool 调用: Δvec/调用=%.2f  Δbar/调用=%.2f'
              % (va - vb, (va - vb) / float(m), ba - bb, (ba - bb) / float(m), ga - gb,
                 (va - vb) / float(pb) if pb else 0.0, (ba - bb) / float(pb) if pb else 0.0))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
