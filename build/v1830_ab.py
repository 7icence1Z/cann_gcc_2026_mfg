# -*- coding: utf-8 -*-
# =====================================================================
# [v1830-c6bin2] 三路对拍 + bn=40 判题拓扑覆盖 + op/Gather 计价 + probe=1 复现
#
# 为什么必须有它（AGENTS ⑳ + §8 第 5 条）：五道门全跑 bn=1，对"每核工作量/分区"零覆盖；
#   而且必须有一条 `probe=1` 的运行 —— v1820 就是被闸 11 的 `a.probe` 在**判题机**上静默关死的
#   （本地 probe=0 ⇒ 本地 40/40 核都进了臂，判题机一次没进 ⇒ 394.002 µs 只剩体积税）。
#   本脚本第 ④ 段专门跑 `probe=1`，并且**父包 v1820 在同一输入上会返回 false**（这正是复现）。
#
# 四件事（全部是 CPU 桩 ⇒ 只证语义与计数，**不是性能证据**）：
#   ① 三路逐 token 对拍：臂开 / `-DV1830_BIN_OFF=1` 臂关 / 父包 `v1801-c6lean`；
#   ② bn=40 每核 `ok=0/1` 计数（`V1830_BIN_TRACE` 钩子）+ `Σnq == m`；
#   ③ 外部指纹：`GatherMask` 计数差 > 0 ⇒ 新臂真的跑了；`Gather` 每查询斜率 ≈ 2/512 ⇒
#      **查询内层没有 Gather**（每块 2 次是查询坐标解交错，与点平面无关）；
#   ④ `probe=1` 复现判题 c6 条件：新臂必须仍然 ok=40/40 且与父包逐 token 同。
#
# 用法：python -X utf8 -B build/v1830_ab.py [bn]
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

OUTD = os.path.join(HERE, 'v1830_c6bin2')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1830-c6bin2')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v1801-c6lean')
P1820 = os.path.join(ROOT, 'ops', 'radius', 'v1820-c6bin')
DRV2 = os.path.join(OUTD, 'drv2.cpp')
LOG = []
FLOW = 10.27          # 每 op 512 lane 的 cycle 价（父包口径：9 块 × 7 op = 63 op/查询 = 648 cycle）
GMASK = 0.56          # 每 lane（lead 的价目表）
GATH = 1.19           # 每 lane（lead 的价目表）


def log(s=''):
    print(s)
    LOG.append(s)


def st23(err):
    """桩的 ST2/ST3 行（ab2dt.parse_stat 只认 STAT/GATE 前缀，这里自己解）。"""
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
    """由冻结的 drv.cpp 生成 drv2.cpp：只加"每核 ok 打印 + Σnq"。"""
    with io.open(DRV, 'r', encoding='utf-8') as f:
        s = f.read()
    assert 'static int g_fail = 0;' in s
    assert '        RadiusRunRange<DD, FP16>(a);' in s
    assert '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }' in s
    s = s.replace('static int g_fail = 0;',
                  'static int g_fail = 0;\n'
                  'int g_ab_ok[64];          // 每核"是否真的进了新臂"\n'
                  'int g_ab_gate[64];        // 判负闸代号\n'
                  'int g_ab_core = 0;\n'
                  'int g_win[8192];          // 每核前 64 条查询的窗口长度（元素数，AGENTS ⑳ 的 win p50/p90）\n'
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


def compose(tag, pkgdir, off, trace):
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
    parts = [
        '// 自动生成，勿手改（build/v1830_ab.py）  %s' % tag,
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


CASES = (
    # name                             n     m     k    r    half  ign   seed  want_ok
    ('c6-n4097-m1200-k16-r3.5-sparse', 4097, 1200, 16, 3.5, 400, False, 18301, 1),
    ('c6-n8191-m1200-k16-r3.5-sparse', 8191, 1200, 16, 3.5, 400, False, 18302, 1),
    ('c6-n8192-m1000-k16-r40-dense',   8192, 1000, 16, 40.0, 4, False, 18303, 1),
    ('c6-n5000-m1000-k16-r6-mid',      5000, 1000, 16, 6.0, 40, False, 18304, 1),
    ('c6-n8191-m600-k16-r3.5-ign',     8191, 600,  16, 3.5, 400, True, 18305, 1),
    ('c6-n4097-m600-k8-r3.5',          4097, 600,   8, 3.5, 400, False, 18306, 1),
    ('nc-n8191-m400-k32',              8191, 400,  32, 3.5, 400, False, 18307, 1),
    ('nc-n9000-m400-k16',              9000, 400,  16, 3.5, 400, False, 18308, 0),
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


def main():
    bn = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    os.makedirs(OUTD, exist_ok=True)
    make_drv2()
    log('=' * 118)
    log('[v1830-c6bin2] 三路对拍 + bn=%d 每核覆盖 + op/Gather 计价 + probe=1 复现   （CPU 桩：语义/计数证据，非性能证据）' % bn)
    log('=' * 118)
    exe_on = compose('on', PKG, False, True)
    exe_off = compose('off', PKG, True, True)
    exe_base = compose('base', BASE, False, True)
    exe_p1820 = compose('p1820', P1820, False, True)

    bad = 0
    log('')
    log('%-33s %-8s %-10s %-8s %-8s %-7s %-8s %s' %
        ('case', 'vs-off', 'vs-parent', 'gmsk+', 'ok=N', 'Σnq==m', 'gate=0核', 'verdict'))
    for (name, n, m, k, r, half, ign, seed, want_ok) in CASES:
        _nm, case = AB.case_of(name, n, m, 2, k, r, ign=ign, seed=seed, half=half)
        fo = os.path.join(OUTD, '_out_on_%s.txt' % name)
        ff = os.path.join(OUTD, '_out_off_%s.txt' % name)
        fb = os.path.join(OUTD, '_out_base_%s.txt' % name)
        ro, eo, oks, gts, nqsum = run_col(exe_on, case, fo, bn)
        rf, ef, _of, _gf, _qf = run_col(exe_off, case, ff, bn)
        rb, eb, _ob, _gb, _qb = run_col(exe_base, case, fb, bn)
        so, sf = AB.parse_stat(eo or ''), AB.parse_stat(ef or '')
        t3o, t3f = st23(eo or ''), st23(ef or '')
        v1, v2 = AB.cmp_bytes(ro, rf), AB.cmp_bytes(ro, rb)
        gmsk_d = t3o.get('gmsk', 0) - t3f.get('gmsk', 0)
        noks = sum(oks) if oks else 0
        nz = sum(1 for g in gts if g == 0)
        ok_nq = (nqsum == m)
        good = (v1 == 'OK') and (v2 == 'OK') and ok_nq
        if want_ok == 1 and (noks != len(oks) or gmsk_d <= 0):
            good = False
        if want_ok == 0 and noks != 0:
            good = False          # 该格本不该进臂（n>8192 等）⇒ 进了就是闸失效
        if not good:
            bad += 1
        log('%-33s %-8s %-10s %-8d %-8s %-7s %-8s %s' %
            (name, v1, v2, gmsk_d, '%d/%d' % (noks, len(oks)), '%d' % nqsum,
             '%d/%d' % (nz, len(gts)), 'OK' if good else 'FAIL'))
        if noks != len(oks):
            hist = {}
            for g in gts:
                hist[g] = hist.get(g, 0) + 1
            log('    闸代号分布: %s' % dict(sorted(hist.items())))
        if len(ro.split()) != 2 * m * k + 1:
            log('    !! token 数 %d != 2*m*k+1 = %d' % (len(ro.split()), 2 * m * k + 1))
            bad += 1

    # ---- ④ probe=1：复现判题机 c6 的条件（v1820 在这里静默 return false）----
    log('')
    log('--- ④ probe=1（判题机 c6 的真实条件；v1820 在同一输入上闸 11 静默返回 false）---')
    for (name, n, m, k, r, half, ign, seed, want_ok) in CASES[:5]:
        _nm, case = AB.case_of(name, n, m, 2, k, r, ign=ign, seed=seed, half=half)
        ro, eo, oks, gts, nqsum = run_col(exe_on, case, os.path.join(OUTD, '_out_pr_%s.txt' % name), bn, probe=1)
        rb, eb, _ob, _gb, _qb = run_col(exe_base, case, os.path.join(OUTD, '_out_prb_%s.txt' % name), bn, probe=1)
        rp, ep, oksp, gtsp, _qp = run_col(exe_p1820, case, os.path.join(OUTD, '_out_prp_%s.txt' % name), bn, probe=1)
        v2 = AB.cmp_bytes(ro, rb)
        noks = sum(oks) if oks else 0
        nokp = sum(oksp) if oksp else 0
        good = (v2 == 'OK') and (noks == len(oks)) and (nqsum == m)
        if not good:
            bad += 1
        log('  %-33s vs-parent=%-6s ok=%d/%d  Σnq=%-5d | v1820 同输入 ok=%d/%d（=0 即复现）'
            % (name, v2, noks, len(oks), nqsum, nokp, len(oksp)))

    # ---- ③ 计价：同 n 两个 m 的差分 ⇒ 每查询 op / Gather / GatherMask，截距/核 = 建表 ----
    log('')
    log('--- ③ 计价（桩计数器；斜率 = 每查询量，截距/bn = 每核建表量）---')
    for (n, tag) in ((8191, 'n8191'), (4097, 'n4097')):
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
        log('  n=%-5d m=%-5d..%-5d' % (n, m1, m2))
        log('     vec : %-9d..%-9d  每查询 op = %7.3f   建表 op/核 = %7.1f  (×%.2f = %6.0f cycle/核)'
            % (v1, v2, sv, iv / bn, FLOW, iv / bn * FLOW))
        log('     gath: %-9d..%-9d  每查询   = %7.4f（= 2/512 说明查询内层无 Gather）  建表 = %.2f/核'
            % (g1, g2, sg, ig / bn))
        log('     gmsk: %-9d..%-9d  每查询   = %7.1f lane-GatherMask（探针口径，见 NOTES §5）  建表 = %.1f/核'
            % (k1, k2, sk, ik / bn))

    log('')
    if bad == 0:
        log('RESULT: PASS   （三路逐 token 全等 + 每核 ok 达标 + Σnq==m + probe=1 仍然生效）')
    else:
        log('RESULT: FAIL   （%d 处不一致）' % bad)
    os.makedirs(OUTD, exist_ok=True)
    with io.open(os.path.join(OUTD, 'ab_v1830.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
