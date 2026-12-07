# -*- coding: utf-8 -*-
# =====================================================================
# [v1840-c6bin3] 三路对拍 + bn=40 判题拓扑覆盖 + op/窗口计价 + NB1 档位表 + probe=1
#
# 与 `build/v1830_ab.py` 同一套方法（不等价复制，是因为 CASES 与计价用的 n 必须换：
#   新臂的覆盖上界 ≈6.3e3，判题 c6 的 n≈4.6e3 在界内；n>上界的用例**应该**回退父臂，判据要反过来写）。
#
# 四件事（全部 CPU 桩 ⇒ 只证语义与计数，**不是性能证据**）：
#   ① 三路逐 token 对拍：臂开 / `-DV1830_BIN_OFF=1` 臂关 / 父包 `v1801-c6lean`；
#   ② bn=40 每核 `ok=0/1`（`V1830_BIN_TRACE` 钩子）+ `Σnq == m`；回退用例要求 **ok 全 0**；
#   ③ 计价：同 n 两个 m 的差分 ⇒ 每查询 op + 每核建表 op；再 ×FLOW/核 折 cycle；
#   ④ `-DV1830_NB1=16/24/32` 三档重编 ⇒ **NB1 档位表**（nmem / tot 上界 / ubEnd / 窗口 p50 / 建表 cycle）。
#
# 用法：python -X utf8 -B build/v1840_ab.py [bn]
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = _load(os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'), 'ab2dt')
SIM, GXX = AB.SIM, AB.GXX
SHIM, DRV = AB.SHIM, AB.DRV

OUTD = os.path.join(HERE, 'v1840_c6bin3')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1840-c6bin3')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v1801-c6lean')
P1820 = os.path.join(ROOT, 'ops', 'radius', 'v1820-c6bin')
DRV2 = os.path.join(OUTD, 'drv2.cpp')
LOG = []
FLOW = 10.27          # 每 op 512 lane 的 cycle 价（父包口径：9 块 × 7 op = 63 op/查询 = 648 cycle）
GMASK = 0.56          # 每 lane
GATH = 1.19           # 每 lane


def log(s=''):
    print(s)
    LOG.append(s)


def st23(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        d[k] = int(v)
    return d


def make_drv2():
    with io.open(DRV, 'r', encoding='utf-8') as f:
        s = f.read()
    assert 'static int g_fail = 0;' in s
    assert '        RadiusRunRange<DD, FP16>(a);' in s
    assert '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }' in s
    s = s.replace('static int g_fail = 0;',
                  'static int g_fail = 0;\n'
                  'int g_ab_ok[64];\nint g_ab_gate[64];\nint g_ab_core = 0;\n'
                  'int g_win[8192];\n'
                  'static long long g_nqsum = 0;', 1)
    s = s.replace('        RadiusRunRange<DD, FP16>(a);',
                  '        g_ab_core = (int)bid;\n'
                  '        g_ab_nq += (long long)(a.q1 - a.q0);\n'
                  '        RadiusRunRange<DD, FP16>(a);', 1)
    s = s.replace('template <int DD, bool FP16>\nstatic void run_one',
                  'static long long g_ab_nq = 0;\n\ntemplate <int DD, bool FP16>\nstatic void run_one', 1)
    s = s.replace('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
                  '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }\n'
                  '    fprintf(stderr, "NQSUM %lld\\n", g_ab_nq);\n'
                  '    g_nqsum += g_ab_nq;\n'
                  '    for (int64_t b2 = 0; b2 < bn; ++b2) {\n'
                  '        fprintf(stderr, "CORE %lld %d %d\\n", (long long)b2, g_ab_ok[b2], g_ab_gate[b2]);\n'
                  '        for (int w2 = 0; w2 < 64; ++w2) {\n'
                  '            if (g_win[b2 * 64 + w2] > 0) {\n'
                  '                fprintf(stderr, "WIN %lld %d %d\\n", (long long)b2, w2, g_win[b2 * 64 + w2]);\n'
                  '            }\n'
                  '        }\n'
                  '    }', 1)
    os.makedirs(OUTD, exist_ok=True)
    with io.open(DRV2, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def compose(tag, pkgdir, off, trace, extra=None):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV2, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(os.path.join(pkgdir, 'op_kernel', 'radius.cpp'))
    fl = ['#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif']
    if off:
        fl.append('#define V1830_BIN_OFF 1')
    if trace:
        fl.append('#define V1830_BIN_TRACE 1')
    if extra:
        fl.extend(extra)
    parts = [
        '// 自动生成，勿手改（build/v1840_ab.py）  %s' % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '\n'.join(fl), shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


# want_ok = 1 ⇒ 该格**必须**进新臂（n ≤ 6.1e3）；0 ⇒ 必须回退父臂（n 超覆盖 / n>8192）
CASES = (
    ('c6-n1025-m600-k16-sparse', 1025, 600, 16, 3.5, 400, False, 18451, 1),
    ('c6-n2049-m600-k16-mid',    2049, 600, 16, 6.0, 40, False, 18452, 1),
    ('c6-n4097-m1200-k16-sparse', 4097, 1200, 16, 3.5, 400, False, 18453, 1),
    ('c6-n5000-m600-k16-mid',    5000, 600, 16, 6.0, 40, False, 18454, 1),
    ('c6-n6144-m600-k16-ign',    6144, 600, 16, 3.5, 400, True, 18455, 1),
    ('c6-n4097-m600-k8-r3.5',    4097, 600, 8, 3.5, 400, False, 18456, 1),
    ('c6-n4097-m400-k32',        4097, 400, 32, 3.5, 400, False, 18457, 1),
    ('nc-n6656-m400-k16',        6656, 400, 16, 3.5, 400, False, 18458, 0),
    ('nc-n8191-m400-k16',        8191, 400, 16, 3.5, 400, False, 18459, 0),
    ('nc-n8192-m400-k16-dense',  8192, 400, 16, 40.0, 4, False, 18460, 0),
    ('nc-n9000-m400-k16',        9000, 400, 16, 3.5, 400, False, 18461, 0),
)


def run_col(exe, case, fo, bn, probe=0):
    r, e = AB.run(exe, case, fo, bn=bn, probe=probe)
    oks = [int(t.split()[2]) for t in (e or '').split('\n') if t.startswith('CORE ')]
    gts = [int(t.split()[3]) for t in (e or '').split('\n') if t.startswith('CORE ')]
    nq = 0
    for t in (e or '').split('\n'):
        if t.startswith('NQSUM '):
            nq = int(t.split()[1])
    return r, e, oks, gts, nq


def layout(n, nb1, qch=1024):
    """与 kernel 里逐字同形的 UB 布局复算（用于在不读内核的前提下给出 nmem / ubEnd）。"""
    nch = (n + qch - 1) // qch
    nmem = ((n + 63 + 7 * nb1 * nch + 64 + 63) // 64) * 64
    cur = 0
    def blk(sz):
        nonlocal cur
        cur = ((cur + 63) // 64) * 64 + sz
    blk(192)                              # mkq
    for _ in range(5):
        blk(nmem * 4)                     # Ax Bx Sid Sx0 Sx1
    blk(qch * 2 * 4)                      # raw
    for _ in range(9):
        blk(qch * 4)                      # id4 idc id8 kf d2 tt sel qv0 qv1
    blk((nb1 + 2) * 4)                    # bs
    blk(8 * nb1 * 4)                      # prf
    return nch, nmem, n + 63 + 7 * nb1 * nch, cur


def pct(v, p):
    if not v:
        return 0
    v = sorted(v)
    i = int(round((len(v) - 1) * p))
    return v[i]


def main():
    bn = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    os.makedirs(OUTD, exist_ok=True)
    make_drv2()
    log('=' * 122)
    log('[v1840-c6bin3] 三路对拍 + bn=%d 每核覆盖 + NB1 档位表 + 计价 + probe=1   （CPU 桩：语义/计数证据，非性能证据）' % bn)
    log('=' * 122)
    exe_on = compose('on', PKG, False, True)
    exe_off = compose('off', PKG, True, True)
    exe_base = compose('base', BASE, False, True)

    bad = 0
    log('')
    log('%-29s %-8s %-10s %-8s %-8s %-7s %-8s %s' %
        ('case', 'vs-off', 'vs-parent', 'gmsk+', 'ok=N', 'Σnq==m', 'gate=0核', 'verdict'))
    for (name, n, m, k, r, half, ign, seed, want_ok) in CASES:
        _nm, case = AB.case_of(name, n, m, 2, k, r, ign=ign, seed=seed, half=half)
        ro, eo, oks, gts, nqsum = run_col(exe_on, case, os.path.join(OUTD, '_out_on_%s.txt' % name), bn)
        rf, ef, _of, _gf, _qf = run_col(exe_off, case, os.path.join(OUTD, '_out_off_%s.txt' % name), bn)
        rb, eb, _ob, _gb, _qb = run_col(exe_base, case, os.path.join(OUTD, '_out_base_%s.txt' % name), bn)
        t3o, t3f = st23(eo or ''), st23(ef or '')
        v1, v2 = AB.cmp_bytes(ro, rf), AB.cmp_bytes(ro, rb)
        gmsk_d = t3o.get('gmsk', 0) - t3f.get('gmsk', 0)
        noks = sum(oks) if oks else 0
        nz = sum(1 for g in gts if g == 0)
        good = (v1 == 'OK') and (v2 == 'OK') and (nqsum == m)
        if want_ok == 1 and (noks != len(oks) or gmsk_d <= 0):
            good = False
        if want_ok == 0 and noks != 0:
            good = False          # 该格超覆盖上界 ⇒ 必须一格都不进臂（否则闸失效）
        if not good:
            bad += 1
        log('%-29s %-8s %-10s %-8d %-8s %-7s %-8s %s' %
            (name, v1, v2, gmsk_d, '%d/%d' % (noks, len(oks)), '%d' % nqsum,
             '%d/%d' % (nz, len(gts)), 'OK' if good else 'FAIL'))
        if noks != len(oks):
            hist = {}
            for g in gts:
                hist[g] = hist.get(g, 0) + 1
            log('    闸代号分布: %s' % dict(sorted(hist.items())))

    # ---- probe=1：复现判题机 c6 的条件 ----
    log('')
    log('--- ④ probe=1（判题机 c6 真实条件；v1820 在同一输入上闸 11 静默 return false）---')
    for (name, n, m, k, r, half, ign, seed, want_ok) in CASES[:5]:
        _nm, case = AB.case_of(name, n, m, 2, k, r, ign=ign, seed=seed, half=half)
        ro, eo, oks, gts, nqsum = run_col(exe_on, case, os.path.join(OUTD, '_out_pr_%s.txt' % name), bn, probe=1)
        rb, eb, _ob, _gb, _qb = run_col(exe_base, case, os.path.join(OUTD, '_out_prb_%s.txt' % name), bn, probe=1)
        v2 = AB.cmp_bytes(ro, rb)
        noks = sum(oks) if oks else 0
        good = (v2 == 'OK') and (noks == len(oks)) and (nqsum == m)
        if not good:
            bad += 1
        log('  %-29s vs-parent=%-6s ok=%d/%d  Σnq=%-5d %s'
            % (name, v2, noks, len(oks), nqsum, 'OK' if good else 'FAIL'))

    # ---- 计价 + NB1 档位表 ----
    log('')
    log('--- ③ 计价（桩计数器；斜率 = 每查询量，截距/bn = 每核建表量）---')
    dims = {}
    for (n, tag) in ((4097, 'n4097'), (2049, 'n2049')):
        m1, m2 = bn, bn * 11
        _a, c1 = AB.case_of('dim-%s-a' % tag, n, m1, 2, 16, 3.5, ign=False, seed=9001, half=400)
        _b, c2 = AB.case_of('dim-%s-b' % tag, n, m2, 2, 16, 3.5, ign=False, seed=9001, half=400)
        _r1, e1, _o1, _g1, _n1 = run_col(exe_on, c1, os.path.join(OUTD, '_dim_a.txt'), bn)
        _r2, e2, _o2, _g2, _n2 = run_col(exe_on, c2, os.path.join(OUTD, '_dim_b.txt'), bn)
        s1, s2 = AB.parse_stat(e1 or ''), AB.parse_stat(e2 or '')
        t1, t2 = st23(e1 or ''), st23(e2 or '')
        v1, v2 = s1.get('vec', 0), s2.get('vec', 0)
        g1, g2 = t1.get('gath', 0), t2.get('gath', 0)
        k1, k2 = t1.get('gmsk', 0), t2.get('gmsk', 0)
        dm = float(m2 - m1)
        sv, sg, sk = (v2 - v1) / dm, (g2 - g1) / dm, (k2 - k1) / dm
        iv, ig, ik = v1 - sv * m1, g1 - sg * m1, k1 - sk * m1
        dims[tag] = dict(vec=sv, gath=sg, gmsk=sk, bvec=iv / bn, bgath=ig / bn, bgmsk=ik / bn)
        log('  n=%-5d m=%-5d..%-5d' % (n, m1, m2))
        log('     vec : %-9d..%-9d  每查询 op = %7.3f   建表 op/核 = %7.1f  (×%.2f = %6.0f cycle/核)'
            % (v1, v2, sv, iv / bn, FLOW, iv / bn * FLOW))
        log('     gath: %-9d..%-9d  每查询   = %7.4f  建表 = %.2f/核' % (g1, g2, sg, ig / bn))
        log('     gmsk: %-9d..%-9d  每查询   = %7.1f lane  建表 = %.1f lane/核' % (k1, k2, sk, ik / bn))

    # ---- ④ NB1 档位表：16 / 24 / 32 ----
    log('')
    log('--- ④ NB1 档位表（n=4097, m=%d, bn=%d：窗宽实测 + 建表 op 实测 × %.2f = cycle/核）---' % (bn, bn, FLOW))
    log('%-5s %-7s %-9s %-8s %-6s %-14s %-9s %-9s %s' %
        ('NB1', 'nch', 'nmem', 'tot界', 'ubEnd', '窗 win p50/p90', '建表op/核', 'cycle/核', '×F5(15000)'))
    tab = []
    for nb1 in (16, 24, 32):
        ex = compose('nb%d' % nb1, PKG, False, True, ['#define V1830_NB1 %d' % nb1])
        m1, m2 = bn, bn * 11
        _a, c1 = AB.case_of('nb%d-a' % nb1, 4097, m1, 2, 16, 3.5, ign=False, seed=9001, half=400)
        _b, c2 = AB.case_of('nb%d-b' % nb1, 4097, m2, 2, 16, 3.5, ign=False, seed=9001, half=400)
        _r1, e1, o1, g1, _n1 = run_col(ex, c1, os.path.join(OUTD, '_nb%d_a.txt' % nb1), bn)
        _r2, e2, o2, g2, _n2 = run_col(ex, c2, os.path.join(OUTD, '_nb%d_b.txt' % nb1), bn)
        s1, s2 = AB.parse_stat(e1 or ''), AB.parse_stat(e2 or '')
        v1, v2 = s1.get('vec', 0), s2.get('vec', 0)
        dm = float(m2 - m1)
        sv = (v2 - v1) / dm
        bvec = (v1 - sv * m1) / bn
        wins = [int(t.split()[3]) for t in (e1 or '').split('\n') if t.startswith('WIN ')]
        nch, nmem, tot, ubEnd = layout(4097, nb1)
        cyc = bvec * FLOW
        tab.append((nb1, nch, nmem, tot, ubEnd, pct(wins, 0.5), pct(wins, 0.9), bvec, cyc, sv))
        log('%-5d %-7d %-9d %-8d %-6d %-14s %-9.1f %-9.0f %s' %
            (nb1, nch, nmem, tot, ubEnd, '%d / %d' % (pct(wins, 0.5), pct(wins, 0.9)),
             bvec, cyc, '%.2f× %s' % (cyc / 15000.0, 'OK' if cyc <= 15000 else '超')))
        assert sum(o1) == len(o1), 'NB1=%d 有核没进臂' % nb1
    log('  （F5′ 预算 = 15 000 cycle/核：建表必须 ≤ 它，否则本包自判负。见 NOTES §7）')
    log('  （nmem/tot界/ubEnd 由 kernel 里逐字同形的布局公式复算；闸 15 `nmem>16384`、闸 16 `ubEnd>188*1024=192512`）')

    # 覆盖上界：逐 n 找闸 16 的最后通过点（NB1=24 = 本包默认档）
    lo = None
    for n in range(4096, 8193, 32):
        nch, nmem, tot, ubEnd = layout(n, 24)
        if ubEnd <= 188 * 1024 and nmem <= 16384:
            lo = n
    log('  （覆盖上界（闸 15/16 都过）≈ n=%d；判题 c6 的 n≈4.6e3 在界内，更大的 n 回退父臂 RadiusC6Lean）' % lo)

    log('')
    if bad == 0:
        log('RESULT: PASS   （三路逐 token 全等 + 每核 ok 达标/回退达标 + Σnq==m + probe=1 仍生效）')
    else:
        log('RESULT: FAIL   （%d 处不一致）' % bad)
    with io.open(os.path.join(OUTD, 'ab_v1840.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
