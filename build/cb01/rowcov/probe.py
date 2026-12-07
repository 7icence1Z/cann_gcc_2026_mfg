# -*- coding: utf-8 -*-
"""rowcov：测量 ops/radius/v1231-idrow 里 `rowOK` 的覆盖率（纯本地计数，不是性能证据）。

本脚本只读 `ops/radius/v1231-idrow/` 的**副本**（build/cb01/rowcov/pkg/）并在副本里插桩；
原包一个字节不改。插桩点（全部由本文件在内存里注入，不改盘上副本）：

  ① RadiusGridScan 入口（`segGate` 那行之后）—— 每核调用次数 / 每核查询数 / segGate 真次数；
  ② 查询 chunk 循环里 `nq` 之后      —— chunk 数 / Σnq / max(nq) / `nq*kk > WSLOT` 的 chunk 数；
  ③ `rowOK` 定义之后                  —— rowOK 真值（去重后的 chunk 数、覆盖查询数、按 (chunk×点块) 的求值次数）；
  ④ `nhx` 计算之后                    —— 进入 m4（`nhx >= 16`）的查询数、有命中的查询数、Σnhx。

打印：每核一行 `ROWCOV bid=...`（由 drv_probe.cpp 在每次 RadiusRunRange 之后调用）。

用法：
  python -B build/cb01/rowcov/probe.py compile
  python -B build/cb01/rowcov/probe.py cells
  python -B build/cb01/rowcov/probe.py msweep
  python -B build/cb01/rowcov/probe.py hsweep
  python -B build/cb01/rowcov/probe.py all
"""
import importlib.util
import io
import math
import os
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ROOT = r'D:\cann_gcc_2026_mfg'
HERE = os.path.join(ROOT, 'build', 'cb01', 'rowcov')
PKG_COPY = os.path.join(HERE, 'pkg')
KERNEL_COPY = os.path.join(PKG_COPY, 'op_kernel', 'radius.cpp')
KERNEL_ORIG = os.path.join(ROOT, 'ops', 'radius', 'v1231-idrow', 'op_kernel', 'radius.cpp')
OUT = os.path.join(HERE, '_out')
DRV = os.path.join(HERE, 'drv_probe.cpp')
LOG = os.path.join(HERE, '_out', 'probe.log')


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AB = _load(os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'), 'ab2dt')
REF = AB.REF
SIM = AB.SIM

GLOBALS = r'''
// ===================== rowcov 插桩（只活在本目录的临时 TU 里）=====================
struct RowCovStat {
    long long calls, segcalls, coreq, chunks, qsum, okchunks, okq, okeval,
              maxnq, overW, m4, m4q, hitq, nhsum;
    int curChunkOK;
};
static RowCovStat g_rc = {0,0,0,0,0,0,0,0,0,0,0,0,0,0};
static unsigned char g_m4seen[1024];

static inline void rowcov_reset() {
    RowCovStat z = {0,0,0,0,0,0,0,0,0,0,0,0,0,0};
    g_rc = z;
    for (int z2 = 0; z2 < 1024; ++z2) { g_m4seen[z2] = 0; }
}

// 每核一行（drv_probe.cpp 在每次 RadiusRunRange 之后调用）
static void rowcov_report(int bid) {
    std::fprintf(stderr,
        "ROWCOV bid=%d calls=%lld segcalls=%lld coreq=%lld chunks=%lld qsum=%lld"
        " okchunks=%lld okq=%lld okeval=%lld maxnq=%lld overW=%lld m4=%lld m4q=%lld hitq=%lld nhsum=%lld\n",
        bid, g_rc.calls, g_rc.segcalls, g_rc.coreq, g_rc.chunks, g_rc.qsum,
        g_rc.okchunks, g_rc.okq, g_rc.okeval, g_rc.maxnq, g_rc.overW,
        g_rc.m4, g_rc.m4q, g_rc.hitq, g_rc.nhsum);
    rowcov_reset();
}
// ==============================================================================
'''

A_SEGGATE = '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'
P_SEGGATE = A_SEGGATE + '\n    { ++g_rc.calls; g_rc.coreq = qs1 - qs0; if (segGate) { ++g_rc.segcalls; } }'

A_NQ = '        const int64_t nq = ((qs1 - qbase) < QM) ? (qs1 - qbase) : QM;'
P_NQ = (A_NQ + '\n'
        '        { ++g_rc.chunks; g_rc.qsum += nq; g_rc.curChunkOK = 0;\n'
        '          if (nq > g_rc.maxnq) { g_rc.maxnq = nq; }\n'
        '          if (nq * kk > (int64_t)WSLOT) { ++g_rc.overW; }\n'
        '          for (int64_t z3 = 0; z3 < nq && z3 < 1024; ++z3) { g_m4seen[z3] = 0; } }')

A_ROWOK = ('            const bool rowOK = bs && sk.burst && (!a.seg) && (!a.ignSame) && (!segGate)\n'
           '                               && (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);')
P_ROWOK = (A_ROWOK + '\n'
           '            if (rowOK) { ++g_rc.okeval;\n'
           '                         if (!g_rc.curChunkOK) { g_rc.curChunkOK = 1; ++g_rc.okchunks; g_rc.okq += nq; } }')

A_NHX = '                    const int64_t nhx = (nh < (kk - cntq)) ? nh : (kk - cntq);'
P_NHX = (A_NHX + '\n'
         '                    if (nhx > 0) { ++g_rc.hitq; g_rc.nhsum += nhx;\n'
         '                        if (nhx >= 16) { ++g_rc.m4;\n'
         '                            const int64_t rel = qi - qbase;\n'
         '                            if (rel >= 0 && rel < 1024 && !g_m4seen[rel]) { g_m4seen[rel] = 1; ++g_rc.m4q; } } }')


def instrument(core):
    for a, p in ((A_SEGGATE, P_SEGGATE), (A_NQ, P_NQ), (A_ROWOK, P_ROWOK), (A_NHX, P_NHX)):
        n = core.count(a)
        assert n == 1, 'anchor 出现 %d 次: %r' % (n, a[:60])
        core = core.replace(a, p)
    return core


def compose(tag='v1', inst=True):
    core = SIM.extract_core(KERNEL_COPY)
    if inst:
        core = instrument(core)
    with io.open(AB.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    tu = os.path.join(OUT, '_tu_%s.cpp' % tag)
    parts = ['// rowcov 自动生成，勿手改（build/cb01/rowcov/probe.py）',
             SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF, GLOBALS, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUT, '_probe_%s.exe' % tag)
    t0 = time.time()
    p = subprocess.run([AB.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile fail')
    print('[compile] %s  %.1f s' % (exe, time.time() - t0))
    return exe


# ---------------------------------------------------------------- fixtures
def uniform_case(name, n, m, d, k, r, dtype='f32', bx=1, by=1, half=400, seed=None, ign=False):
    if seed is None:
        seed = 1000 + n % 997
    _nm, c = AB.case_of(name, n, m, d, k, r, ign=ign, dtype=dtype, seed=seed,
                        same=False, bx=bx, by=by, half=half)
    return c


def controlled_case(name, sites, j, d, k, r=4.0, dtype='f32'):
    """受控点云：每个查询恰好命中 j 个点（站点间距 4r，点距站点中心 0.5r）。"""
    g = int(math.ceil(math.sqrt(float(sites))))
    S = 4.0 * r
    qs = []
    pts = []
    for t in range(sites):
        ix, iy = divmod(t, g)
        c = [0.0] * d
        c[0] = ix * S
        if d > 1:
            c[1] = iy * S
        qs.append(c)
        for a in range(j):
            ang = 2.0 * math.pi * a / max(j, 1)
            off = [0.0] * d
            off[0] = 0.5 * r * math.cos(ang)
            if d > 1:
                off[1] = 0.5 * r * math.sin(ang)
            pts.append([c[z] + off[z] for z in range(d)])
    import numpy as np
    x = np.array(pts, dtype=np.float32)
    y = np.array(qs, dtype=np.float32)
    c = REF._mk_case(x, y, r, k, [0, len(x)], [0, len(y)], ignore_same=False, dtype=dtype)
    return c


def hits_per_query(x, y, r, dtype='f32'):
    """用例本身的命中数分布（Python 侧独立算，用来标 h；不是内核读数）。"""
    import numpy as np
    if dtype == 'f16':
        x = x.astype(np.float16).astype(np.float32)
        y = y.astype(np.float16).astype(np.float32)
    r2 = float(np.float32(r)) ** 2
    hs = np.zeros(len(y), dtype=np.int64)
    CH = 256
    for i in range(0, len(y), CH):
        yy = y[i:i + CH]
        d2 = ((yy[:, None, :] - x[None, :, :]) ** 2).sum(-1)
        hs[i:i + CH] = (d2 <= r2).sum(-1)
    return hs


# ---------------------------------------------------------------- run + parse
def run_case(exe, case, bn, tag='x'):
    outp = os.path.join(OUT, '_out_%s.txt' % tag)
    t0 = time.time()
    raw, err = AB.run(exe, case, outp, bn)
    dt = time.time() - t0
    rows = []
    for ln in (err or '').split('\n'):
        if ln.startswith('ROWCOV '):
            d = {}
            for kv in ln.split()[1:]:
                a, b = kv.split('=')
                d[a] = int(b)
            rows.append(d)
    return rows, raw, err, dt


def agg(rows, m):
    s = dict(calls=0, segcalls=0, chunks=0, qsum=0, okchunks=0, okq=0, okeval=0,
             maxnq=0, overW=0, m4=0, m4q=0, hitq=0, nhsum=0)
    for r in rows:
        for k in s:
            if k != 'maxnq':
                s[k] += r.get(k, 0)
        s['maxnq'] = max(s['maxnq'], r.get('maxnq', 0))
    s['m'] = m
    s['cov'] = (100.0 * s['okq'] / m) if m else 0.0
    return s


def show(tag, rows, m, extra=''):
    s = agg(rows, m)
    print('%s  %s' % (tag, extra))
    print('   核数=%d  GridScan 调用=%d (segGate 真 %d)  chunk=%d  Σnq=%d(m=%d)  maxnq=%d  nslot>WSLOT 的 chunk=%d'
          % (len(rows), s['calls'], s['segcalls'], s['chunks'], s['qsum'], m, s['maxnq'], s['overW']))
    print('   rowOK 真: chunk=%d  覆盖查询=%d  覆盖率=%.2f%%  (chunk×点块)求值=%d'
          % (s['okchunks'], s['okq'], s['cov'], s['okeval']))
    print('   进 m4(nhx>=16): 事件=%d  去重查询=%d (%.1f%% of covered)  有命中查询=%d  Σnhx=%d'
          % (s['m4'], s['m4q'], (100.0 * s['m4q'] / s['okq']) if s['okq'] else 0.0, s['hitq'], s['nhsum']))
    if s['maxnq'] > 64:
        big = [r for r in rows if r.get('maxnq', 0) > 64]
        print('   ⚠ 大 nq 的核（前 6）:', [(r['bid'], r['coreq'], r['chunks'], r['maxnq']) for r in big[:6]])
    return s


# ---------------------------------------------------------------- phases
CELLS = [
    # key, 说明, m, n, d, k, dtype, bx, by, bn
    ('c1', 'd3/f32/k32 单批', 75, 448, 3, 32, 'f32', 1, 1, 20),
    ('c2', 'd2/f32/k32 bx=3', 20, 448, 2, 32, 'f32', 3, 1, 20),
    ('c3', 'd2/f16/k64 单批', 1250, 16385, 2, 64, 'f16', 1, 1, 40),
    ('c4', 'd2/f32/k64 单批(cells 臂)', 8000, 16384, 2, 64, 'f32', 1, 1, 40),
    ('c5', 'd3/f16/k64 单批(cells 臂)', 5100, 57344, 3, 64, 'f16', 1, 1, 40),
    ('c6', 'd2/f32/k16 单批(判题 m 假设)', 52028, 4097, 2, 16, 'f32', 1, 1, 40),
    ('c7', 'd2/f16/k32 单批', 75, 448, 2, 32, 'f16', 1, 1, 20),
    ('c8', 'd3/f16/k32 bx=1 by=2', 20, 448, 3, 32, 'f16', 1, 2, 20),
]


def phase_cells(exe, only=None):
    print('\n===== ④ 逐格（判题形状；bn = 判题拓扑）=====')
    for key, desc, m, n, d, k, dt, bx, by, bn in CELLS:
        if only and key not in only:
            continue
        # 密度：n/m 很小（c6）时用受控 j 不可行 ⇒ 统一用 r 标到「期望 h≈16~37」的均匀云
        r = 6.0
        name = '%s_n%d_m%d_k%d_%s' % (key, n, m, k, dt)
        case = uniform_case(name, n, m, d, k, r, dtype=dt, bx=bx, by=by)
        try:
            rows, raw, err, secs = run_case(exe, case, bn, tag=key)
        except Exception as e:
            print('%s  %s  ERROR %s' % (key, desc, e))
            continue
        show('%s  m=%d n=%d k=%d d=%d %s bx=%d by=%d bn=%d (r=%.1f) [%.1fs]'
             % (key, m, n, k, d, dt, bx, by, bn, r, secs), rows, m, extra=desc)


def phase_msweep(exe, n=512, k=16, d=2, dt='f32'):
    print('\n===== ⑤ m 扫描（c6 形状：k=16/d=2/f32/bn=40，n=%d）=====' % n)
    print('   m      每核查询 maxnq  chunk  rowOK真chunk 覆盖查询 覆盖率   进m4   nslot>WSLOT')
    for m in (1024, 4096, 8192, 10240, 10241, 12288, 20000, 40000, 52028, 60000):
        r = (16.0 * 160000.0 / (n * math.pi)) ** 0.5  # 期望 h≈16
        name = 'msweep_n%d_m%d' % (n, m)
        case = uniform_case(name, n, m, d, k, r, dtype=dt)
        rows, raw, err, secs = run_case(exe, case, 40, tag='ms')
        s = agg(rows, m)
        percore = (m + 39) // 40
        print('  %6d  %6d   %4d  %4d      %4d      %6d  %7.2f%%  %5d     %5d   (%.1fs)'
              % (m, percore, s['maxnq'], s['chunks'], s['okchunks'], s['okq'], s['cov'],
                 s['m4q'], s['overW'], secs))


def phase_msweep_bign(exe):
    print('\n===== ⑤b 大 n 复核（n=4097，判题 c6 的 n 下界）=====')
    for m in (10240, 52028):
        r = (16.0 * 160000.0 / (4097 * math.pi)) ** 0.5
        name = 'msweep_bign_m%d' % m
        case = uniform_case(name, 4097, m, 2, 16, r, dtype='f32')
        rows, raw, err, secs = run_case(exe, case, 40, tag='mb')
        show('c6-like m=%d n=4097 k=16 [%.1fs]' % (m, secs), rows, m)


def phase_hsweep(exe, sites=1024, d=2, k=16, dt='f32'):
    print('\n===== ⑥ h 扫描（受控点云：每查询恰好 j 命中；bn=40，sites=%d，k=%d）=====' % (sites, k))
    print('   j     n     rowOK真chunk 覆盖查询 覆盖率   进m4   有命中    Σnhx')
    for j in (4, 8, 15, 16, 17, 32):
        name = 'hsweep_j%d' % j
        case = controlled_case(name, sites, j, d, k, r=4.0, dtype=dt)
        rows, raw, err, secs = run_case(exe, case, 40, tag='hs')
        s = agg(rows, sites)
        print('  %3d  %6d      %4d      %6d  %7.2f%%  %5d  %6d  %7d   (%.1fs)'
              % (j, sites * j, s['okchunks'], s['okq'], s['cov'], s['m4q'], s['hitq'], s['nhsum'], secs))


def phase_verify(exe):
    """多密度不变性 + 语义抽查（A==B 只看有命中的受控用例）。"""
    print('\n===== ⑦ 覆盖率的 n / h 不变性抽查（m=1024, k=16, bn=40）=====')
    for n in (256, 512, 2048, 4097):
        r = (16.0 * 160000.0 / (n * math.pi)) ** 0.5
        case = uniform_case('inv_n%d' % n, n, 1024, 2, 16, r)
        rows, raw, err, secs = run_case(exe, case, 40, tag='inv')
        s = agg(rows, 1024)
        print('  n=%4d  chunk=%3d  rowOK真chunk=%3d  覆盖=%d (%.1f%%)  maxnq=%d  [%.1fs]'
              % (n, s['chunks'], s['okchunks'], s['okq'], s['cov'], s['maxnq'], secs))


def phase_density(exe):
    """同形状、只改 r ⇒ 覆盖率不变、m4 随 h 变（两件事分开报）。"""
    print('\n===== ⑥b 密度扫描（同形状只改 r；覆盖率应与 r 无关）=====')
    rows_def = [
        ('c1', 75, 448, 3, 32, 'f32', 1, 1, 20, (6.0, 40.0, 120.0, 400.0)),
        ('c7', 75, 448, 2, 32, 'f16', 1, 1, 20, (6.0, 40.0, 120.0, 400.0)),
        ('c3', 1250, 16385, 2, 64, 'f16', 1, 1, 40, (6.0, 10.0, 20.0, 40.0)),
    ]
    for key, m, n, d, k, dt, bx, by, bn, rs in rows_def:
        print('  %s  m=%d n=%d k=%d d=%d %s bn=%d' % (key, m, n, k, d, dt, bn))
        print('     r     覆盖率   rowOK真chunk  进m4(去重)  有命中   Σnhx   maxnq  nslot>W')
        for r in rs:
            case = uniform_case('%s_r%g' % (key, r), n, m, d, k, r, dtype=dt, bx=bx, by=by)
            rows, raw, err, secs = run_case(exe, case, bn, tag='%s_d%g' % (key, r))
            s = agg(rows, m)
            print('    %5.1f  %7.2f%%      %4d       %6d  %6d %7d   %4d   %4d'
                  % (r, s['cov'], s['okchunks'], s['m4q'], s['hitq'], s['nhsum'], s['maxnq'], s['overW']))


def phase_ab(exe):
    """插桩透明性：同一份副本、插桩 vs 不插桩，逐字节比 out。"""
    print('\n===== ⑦b 插桩透明性（同副本 A/B 逐字节对拍）=====')
    exe_b = compose(tag='v1_noinst', inst=False)
    cases = [
        ('ab_h4',  controlled_case('ab_h4', 256, 4, 2, 16, r=4.0)),
        ('ab_h32', controlled_case('ab_h32', 256, 32, 2, 16, r=4.0)),
        ('ab_c1',  uniform_case('ab_c1', 448, 75, 3, 32, 6.0, dtype='f32')),
        ('ab_c3',  uniform_case('ab_c3', 4097, 300, 2, 64, 6.0, dtype='f16')),
        ('ab_seg', uniform_case('ab_seg', 448, 20, 2, 32, 6.0, dtype='f32', bx=3)),
        ('ab_f16', uniform_case('ab_f16', 448, 20, 3, 32, 6.0, dtype='f16', by=2)),
    ]
    for nm, c in cases:
        _, _, err_a, _ = run_case(exe, c, 20, tag='abA_' + nm)
        _, _, err_b, _ = run_case(exe_b, c, 20, tag='abB_' + nm)
        fa = os.path.join(OUT, '_out_abA_%s.txt' % nm)
        fb = os.path.join(OUT, '_out_abB_%s.txt' % nm)
        a = io.open(fa, 'rb').read()
        b = io.open(fb, 'rb').read()
        print('  %-8s out %s  (%d B)' % (nm, 'IDENTICAL' if a == b else 'DIFF', len(a)))


def phase_m4dense(exe):
    """rowOK 已为真（m=10240，每核 256，k=16）时，m4 到底吃掉多少查询。
    改变 h：`nhx >= 16` 是**单个点块内**的命中数，块数 = ceil(n/512)，h 摊到多块 ⇒ 门天然难过。"""
    print('\n===== ⑥c m4 的真实上座率（rowOK 已 100%：m=10240, 每核 256, k=16, bn=40）=====')
    print('   n      h目标  实测h(均值/max)  点块数  覆盖率   进m4(去重)  m4/覆盖')
    for n in (4097, 8192):
        for ht in (16, 37, 128, 512):
            r = min(300.0, (ht * 160000.0 / (n * math.pi)) ** 0.5)
            case = uniform_case('m4d_n%d_h%d' % (n, ht), n, 10240, 2, 16, r, dtype='f32')
            hs = hits_per_query(case.x, case.y, r)
            rows, raw, err, secs = run_case(exe, case, 40, tag='m4d')
            s = agg(rows, 10240)
            print('  %5d   %5d   %7.1f / %-5d  %5d  %7.2f%%     %6d   %5.1f%%   [%.1fs]'
                  % (n, ht, hs.mean(), hs.max(), (n + 511) // 512, s['cov'], s['m4q'],
                     (100.0 * s['m4q'] / s['okq']) if s['okq'] else 0.0, secs))


def phase_repro(exe):
    """复现上一轮 `build/cb01/planA/COV_REPORT.txt` 的 c6 fixture（m=520, n=4097, k=16, bn=40）。"""
    print('\n===== ⑦c 复现 planA 的 c6 读数（m=520, n=4097, k=16, bn=40）=====')
    case = uniform_case('repro_c6_m520', 4097, 520, 2, 16, 6.0, dtype='f32')
    rows, raw, err, secs = run_case(exe, case, 40, tag='repro')
    s = agg(rows, 520)
    print('  核数=%d chunk=%d (chunk×点块)求值=%d 去重rowOK真chunk=%d 覆盖查询=%d 覆盖率=%.2f%% maxnq=%d'
          % (len(rows), s['chunks'], s['okeval'], s['okchunks'], s['okq'], s['cov'], s['maxnq']))
    print('  planA 当年读数：chunk rowOK=360 / 查询=4680（=360 次求值 × 每次 13 条）')


def phase_knee(exe):
    """拐点是否等于 每核 = 4096/k：三个 k 各测边界前后一档。"""
    print('\n===== ⑤c 拐点 = 4096/k（bn=40，n=2048，每核 = m/40）=====')
    print('   k    m      每核   WSLOT/k   rowOK真chunk 覆盖查询 覆盖率   overW  segGate核')
    for k in (16, 32, 64):
        lim = 4096 // k
        for m in (40 * lim, 40 * lim + 40):
            case = uniform_case('knee_k%d_m%d' % (k, m), 2048, m, 2, k, 6.0, dtype='f32')
            rows, raw, err, secs = run_case(exe, case, 40, tag='knee')
            s = agg(rows, m)
            print('  %3d  %6d  %5d   %5d       %4d      %6d  %7.2f%%  %5d      %3d'
                  % (k, m, m // 40, lim, s['okchunks'], s['okq'], s['cov'], s['overW'], s['segcalls']))


def main():
    os.makedirs(OUT, exist_ok=True)
    what = sys.argv[1] if len(sys.argv) > 1 else 'all'
    only = set(sys.argv[2].split(',')) if len(sys.argv) > 2 else None
    t0 = time.time()
    if what == 'compile':
        compose()
        print('OK')
        return
    exe = compose()
    if what in ('cells', 'all'):
        phase_cells(exe, only)
    if what in ('msweep', 'all'):
        phase_msweep(exe)
        phase_msweep_bign(exe)
    if what in ('hsweep', 'all'):
        phase_hsweep(exe)
    if what in ('density', 'all'):
        phase_density(exe)
    if what in ('m4dense', 'all'):
        phase_m4dense(exe)
    if what in ('ab', 'all'):
        phase_ab(exe)
    if what in ('repro', 'all'):
        phase_repro(exe)
    if what in ('knee', 'all'):
        phase_knee(exe)
    if what == 'verify':
        phase_verify(exe)
    print('\n[done] %.1f s' % (time.time() - t0))


if __name__ == '__main__':
    main()
