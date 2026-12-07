# -*- coding: utf-8 -*-
# =====================================================================
# [v1820-c6bin] 三路对拍 + bn=40 判题拓扑覆盖 + op 计价实测
#
# 为什么必须有它（AGENTS §9 ⑳）：五道门全跑 bn=1，对"每核工作量 / 分区"零覆盖；
#   而且 A 列不定义 RADIUS_HAVE_VEC ⇒ 只证明"向量臂 == 标量臂"，不证明新臂**被执行**。
# 本脚本做四件事（全部是 CPU 桩 ⇒ 只证语义与 op 计数，**不是性能证据**）：
#   ① 三路逐 token 对拍：臂开 / `-DV1820_BIN_OFF=1` 臂关 / 父包 `v1801-c6lean`（血统基线）；
#   ② bn=40 每核 `ok=0/1` 计数（内核里的 `V1820_BIN_TRACE` 钩子）+ `Σnq == m` 校验；
#   ③ 外部指纹：`Gather` 计数（`ST2 gath=`）在臂开时必然 > 臂关 ⇒ 证明分箱臂真的跑了；
#   ④ 计价：同一 n、两个 m 的 `vec` 计数差分 ⇒ 每查询 op 数与建表 op/核（×10.27 cycle = F5′ 判据）。
#
# 用法：python -X utf8 -B build/v1820_c6bin_ab.py [bn]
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

OUTD = os.path.join(HERE, 'v1820_c6bin')
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1820-c6bin')
BASE = os.path.join(ROOT, 'ops', 'radius', 'v1801-c6lean')
DRV2 = os.path.join(OUTD, 'drv2.cpp')
LOG = []
FLOW = 10.27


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
        fl.append('#define V1820_BIN_OFF 1')
    if trace:
        fl.append('#define V1820_BIN_TRACE 1')
    parts = [
        '// 自动生成，勿手改（build/v1820_c6bin_ab.py）  %s' % tag,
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
    ('c6-n4097-m1200-k16-r3.5-sparse', 4097, 1200, 16, 3.5, 400, False, 18201, 1),
    ('c6-n8191-m1200-k16-r3.5-sparse', 8191, 1200, 16, 3.5, 400, False, 18202, 1),
    ('c6-n8192-m1000-k16-r40-dense',   8192, 1000, 16, 40.0, 4, False, 18203, 0),
    ('c6-n5000-m1000-k16-r6-mid',      5000, 1000, 16, 6.0, 40, False, 18204, 1),
    ('c6-n8191-m600-k16-r3.5-ign',     8191, 600,  16, 3.5, 400, True, 18205, 1),
    ('c6-n4097-m600-k8-r3.5',          4097, 600,   8, 3.5, 400, False, 18206, 1),
    ('nc-n8191-m400-k32',              8191, 400,  32, 3.5, 400, False, 18207, 0),
    ('nc-n9000-m400-k16',              9000, 400,  16, 3.5, 400, False, 18208, 0),
)


def main():
    bn = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    os.makedirs(OUTD, exist_ok=True)
    make_drv2()
    log('=' * 112)
    log('[v1820-c6bin] 三路对拍 + bn=%d 每核覆盖 + op 计价   （CPU 桩：语义/计数证据，非性能证据）' % bn)
    log('=' * 112)
    exe_on = compose('on', PKG, False, True)
    exe_off = compose('off', PKG, True, True)
    exe_base = compose('base', BASE, False, True)

    bad = 0
    log('')
    log('%-33s %-9s %-11s %-9s %-7s %-7s %s' %
        ('case', 'vs-off', 'vs-parent', 'gath+', 'ok=N', 'Σnq==m', 'verdict'))
    for (name, n, m, k, r, half, ign, seed, want_ok) in CASES:
        _nm, case = AB.case_of(name, n, m, 2, k, r, ign=ign, seed=seed, half=half)
        fo = os.path.join(OUTD, '_out_on_%s.txt' % name)
        ff = os.path.join(OUTD, '_out_off_%s.txt' % name)
        fb = os.path.join(OUTD, '_out_base_%s.txt' % name)
        ro, eo = AB.run(exe_on, case, fo, bn=bn)
        rf, ef = AB.run(exe_off, case, ff, bn=bn)
        rb, eb = AB.run(exe_base, case, fb, bn=bn)
        so, sf = AB.parse_stat(eo), AB.parse_stat(ef)
        t2o, t2f = st23(eo), st23(ef)
        v1, v2 = AB.cmp_bytes(ro, rf), AB.cmp_bytes(ro, rb)
        gath_d = t2o.get('gmsk', 0) - t2f.get('gmsk', 0)
        oks = [int(t.split()[2]) for t in eo.split('\n') if t.startswith('CORE ')]
        gts = [int(t.split()[3]) for t in eo.split('\n') if t.startswith('CORE ')]
        noks = sum(oks) if oks else 0
        nqsum = 0
        for t in eo.split('\n'):
            if t.startswith('NQSUM '):
                nqsum = int(t.split()[1])
        ok_nq = (nqsum == m)
        good = (v1 == 'OK') and (v2 == 'OK') and ok_nq
        if want_ok == 1 and (noks != len(oks) or gath_d <= 0):
            good = False
        if not good:
            bad += 1
        log('%-33s %-9s %-11s %-9d %-7s %-7s %s' %
            (name, v1, v2, gath_d, '%d/%d' % (noks, len(oks)),
             '%d' % nqsum, 'OK' if good else 'FAIL'))
        if noks != len(oks):
            hist = {}
            for g in gts:
                hist[g] = hist.get(g, 0) + 1
            log('    闸代号分布: %s' % dict(sorted(hist.items())))
        toks = ro.split() if ro else []
        if len(toks) != 2 * m * k + 1:
            log('    !! token 数 %d != 2*m*k+1 = %d' % (len(toks), 2 * m * k + 1))
            bad += 1

    # ---- 计价：同 n 两个 m 的 vec 差分 ⇒ 每查询 op 数与建表 op/核 ----
    log('')
    log('--- 计价（桩计数器；每查询 op 数 = 差分斜率，建表 op/核 = 截距/bn）---')
    for (n, tag) in ((8191, 'n8191'), (4097, 'n4097')):
        m1, m2 = bn, bn * 11
        _a, c1 = AB.case_of('dim-%s-a' % tag, n, m1, 2, 16, 3.5, ign=False, seed=9001, half=400)
        _b, c2 = AB.case_of('dim-%s-b' % tag, n, m2, 2, 16, 3.5, ign=False, seed=9001, half=400)
        _r, e1 = AB.run(exe_on, c1, os.path.join(OUTD, '_dim_a.txt'), bn=bn)
        _r, e2 = AB.run(exe_on, c2, os.path.join(OUTD, '_dim_b.txt'), bn=bn)
        s1, s2 = AB.parse_stat(e1), AB.parse_stat(e2)
        v1, v2 = s1.get('vec', 0), s2.get('vec', 0)
        slope = (v2 - v1) / float(m2 - m1)
        icept = v1 - slope * m1
        log('  n=%-5d m=%-5d..%-5d  vec=%-9d..%-9d  每查询 op = %.3f   建表 op/核 = %.1f '
            '（×%.2f cycle ⇒ %.0f cycle/核）'
            % (n, m1, m2, v1, v2, slope, icept / bn, FLOW, icept / bn * FLOW))

    log('')
    if bad == 0:
        log('RESULT: PASS   （三路逐 token 全等 + 每核 ok 达标 + Σnq==m）')
    else:
        log('RESULT: FAIL   （%d 处不一致）' % bad)
    with io.open(os.path.join(OUTD, 'ab_v1820.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
