# -*- coding: utf-8 -*-
"""c4 机身条数实测：v940-c2vec 的格子臂（RadiusCellRows/Group/Exact）逐条计数。

只写 build/cb01/rowcov/。插桩只存在于内存拼出的临时 TU 里；pkg_c4 是逐字节副本。
用法：python -B build/cb01/rowcov/probe_c4.py run|ab|all
"""
import importlib.util
import io
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PKG = os.path.join(HERE, 'pkg_c4')
OUT = os.path.join(HERE, '_out_c4')
DRV = os.path.join(HERE, 'drv_c4.cpp')
KERNEL = os.path.join(PKG, 'op_kernel', 'radius.cpp')
GXX = r'C:\mingw64\bin\g++.exe'


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P = _load(os.path.join(HERE, 'probe.py'), 'probe')
AB = P.AB
SIM = P.SIM

GLOBALS = r'''
// ===================== c4 条数插桩（只活在本目录的临时 TU 里）=====================
struct C4Stat {
    long long qcells, arm_taken, grid_calls, gate_reject, core_q, q0, q1, curq0, curq1;
    long long rows_calls, rows_slab, rows_sel, rows_hit;
    long long grp_calls, grp_slab, grp_cand, flush, flush_al, flush_q, grp_loadp, ys_set, tail_fill;
    long long ex_calls, exq, ex_skip, ex_al, nh_total, hitloop, hit_store, fast_gate, fast_ok, pend, tailp;
};
static C4Stat g_c4;
struct C4Ph { long long vec, cmp, gmsk, gath, dcc, get, set, getgm, bar, sf, wait; };
static C4Ph g_c4ph[4];
static C4Ph g_c4t0, g_c4t1, g_c4t2, g_c4t3;
static unsigned short g_qcls[65536];
static unsigned int    g_qal[65536];
static unsigned short  g_qhit[65536];
static long long g_c4_mm = 0;

static inline void c4put(C4Ph &s) {
    s.vec = g_n_vec; s.cmp = g_n_cmp; s.gmsk = g_n_gmsk; s.gath = g_n_gath;
    s.dcc = g_n_dcc; s.get = g_n_get; s.set = g_n_set; s.getgm = g_n_get_gm;
    s.bar = g_n_bar; s.sf = g_n_sf; s.wait = g_n_wait;
}
static inline void c4acc(int p, const C4Ph &b, const C4Ph &e) {
    C4Ph &a = g_c4ph[p];
    a.vec += e.vec - b.vec; a.cmp += e.cmp - b.cmp; a.gmsk += e.gmsk - b.gmsk;
    a.gath += e.gath - b.gath; a.dcc += e.dcc - b.dcc; a.get += e.get - b.get;
    a.set += e.set - b.set; a.getgm += e.getgm - b.getgm; a.bar += e.bar - b.bar;
    a.sf += e.sf - b.sf; a.wait += e.wait - b.wait;
}
static inline void c4_beg(C4Ph &t) { c4put(t); }
static inline void c4_end(int p, const C4Ph &t) { C4Ph e; c4put(e); c4acc(p, t, e); }
#define c4q_beg() do { ++g_c4.qcells; g_c4.q0 = g_c4.curq0; g_c4.q1 = g_c4.curq1; c4_beg(g_c4t0); } while (0)
#define c4q_end() do { c4_end(0, g_c4t0); } while (0)
#define c4r_beg() do { c4_beg(g_c4t1); } while (0)
#define c4r_end() do { c4_end(1, g_c4t1); } while (0)
#define c4g_beg() do { c4_beg(g_c4t2); } while (0)
#define c4g_end() do { c4_end(2, g_c4t2); } while (0)
#define c4e_beg() do { c4_beg(g_c4t3); } while (0)
#define c4e_end() do { c4_end(3, g_c4t3); } while (0)

static void c4_hist_line(const char *tag, int bid) {
    long long cls[4] = {0,0,0,0};
    long long alb[5] = {0,0,0,0,0};
    long long hb[6] = {0,0,0,0,0,0};
    for (long long i = 0; i < g_c4_mm; ++i) {
        int c = (int)g_qcls[i]; cls[c > 3 ? 3 : c]++;
        unsigned a = g_qal[i];
        int k = a == 0 ? 0 : (a <= 256 ? 1 : (a <= 512 ? 2 : (a <= 1024 ? 3 : 4)));
        alb[k]++;
        int h = (int)g_qhit[i];
        hb[h == 0 ? 0 : (h < 16 ? 1 : (h < 32 ? 2 : (h < 48 ? 3 : (h < 64 ? 4 : 5))))]++;
    }
    std::fprintf(stderr, "C4H %s bid=%d cls=%lld,%lld,%lld,%lld al=%lld,%lld,%lld,%lld,%lld hit=%lld,%lld,%lld,%lld,%lld,%lld\n",
                 tag, bid, cls[0], cls[1], cls[2], cls[3],
                 alb[0], alb[1], alb[2], alb[3], alb[4],
                 hb[0], hb[1], hb[2], hb[3], hb[4], hb[5]);
}

static void c4_report(int bid, int last) {
    C4Ph *p = g_c4ph;
    std::fprintf(stderr,
        "C4 bid=%d coreq=%lld qcells=%lld arm_taken=%lld grid_calls=%lld gate_reject=%lld"
        " rows_calls=%lld rows_slab=%lld rows_sel=%lld rows_hit=%lld"
        " grp_calls=%lld grp_slab=%lld grp_cand=%lld flush=%lld flush_al=%lld grp_loadp=%lld ys_set=%lld tail_fill=%lld"
        " ex_calls=%lld exq=%lld ex_skip=%lld ex_al=%lld nh=%lld hitloop=%lld hit_store=%lld fast_gate=%lld fast_ok=%lld pend=%lld tailp=%lld"
        " P0=%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld"
        " P1=%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld"
        " P2=%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld"
        " P3=%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld,%lld\n",
        bid, g_c4.core_q, g_c4.qcells, g_c4.arm_taken, g_c4.grid_calls, g_c4.gate_reject,
        g_c4.rows_calls, g_c4.rows_slab, g_c4.rows_sel, g_c4.rows_hit,
        g_c4.grp_calls, g_c4.grp_slab, g_c4.grp_cand, g_c4.flush, g_c4.flush_al, g_c4.grp_loadp, g_c4.ys_set, g_c4.tail_fill,
        g_c4.ex_calls, g_c4.exq, g_c4.ex_skip, g_c4.ex_al, g_c4.nh_total, g_c4.hitloop, g_c4.hit_store,
        g_c4.fast_gate, g_c4.fast_ok, g_c4.pend, g_c4.tailp,
        p[0].vec, p[0].cmp, p[0].gmsk, p[0].gath, p[0].dcc, p[0].get, p[0].set, p[0].bar, p[0].getgm,
        p[1].vec, p[1].cmp, p[1].gmsk, p[1].gath, p[1].dcc, p[1].get, p[1].set, p[1].bar, p[1].getgm,
        p[2].vec, p[2].cmp, p[2].gmsk, p[2].gath, p[2].dcc, p[2].get, p[2].set, p[2].bar, p[2].getgm,
        p[3].vec, p[3].cmp, p[3].gmsk, p[3].gath, p[3].dcc, p[3].get, p[3].set, p[3].bar, p[3].getgm);
    if (last) { c4_hist_line("C4H", bid); }
    g_c4 = C4Stat();    for (int z = 0; z < 4; ++z) { g_c4ph[z] = C4Ph(); }
}
// ==============================================================================
'''

ANCHORS = [
    # --- 路由：证明 c4 进的是格子臂、GridScan 没被调用
    ('        a0!=0 || a1!=0 || b0<slots || b1<slots) { return false; }',
     '        a0!=0 || a1!=0 || b0<slots || b1<slots) { ++g_c4.gate_reject; return false; }'),
    ('    const int nc = (a.n > 32768) ? 40 : 80;',
     '    g_c4_mm = a.m; g_c4.curq0 = qs0; g_c4.curq1 = qs1; g_c4.core_q += (qs1 - qs0);\n    c4q_beg();\n    const int nc = (a.n > 32768) ? 40 : 80;'),
    ('    PipeBarrier<PIPE_ALL>();\n    return true;',
     '    PipeBarrier<PIPE_ALL>();\n    c4q_end();\n    return true;'),
    ('        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '        RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { ++g_c4.arm_taken; return; }'),
    ('        if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '        ++g_c4.grid_calls; if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    ('        if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }',
     '        ++g_c4.grid_calls; if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'),
    # --- Rows：分类
    ('    int found = 0;\n    for (int st=0; st<length; st+=u.slab) {',
     '    int found = 0;\n    ++g_c4.rows_calls; c4r_beg();\n    for (int st=0; st<length; st+=u.slab) {'),
    ('        RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len);',
     '        ++g_c4.rows_slab;\n        RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len);'),
    ('        for (int j=0; j<(int)count; ++j) { u.rows.SetValue(found++, st + u.hits.GetValue(j)/(4*DD)); }',
     '        for (int j=0; j<(int)count; ++j) { int rel=(int)(u.hits.GetValue(j)/(4*DD));'
     ' u.rows.SetValue(found++, (uint16_t)(st+rel)); ++g_c4.rows_hit; ++g_qcls[epoch+st+rel]; }'),
    ('    return found;',
     '    g_c4.rows_sel += found; c4r_end();\n    return found;'),
    # --- Group：建候选
    ('                                       int first, int nq) {\n    float lo[3]={}, hi[3]={};',
     '                                       int first, int nq) {\n    ++g_c4.grp_calls; c4g_beg();\n    float lo[3]={}, hi[3]={};'),
    ('        RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),p[0],p[1],p[2]);',
     '        RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),p[0],p[1],p[2]); ++g_c4.grp_loadp;'),
    ('            u.ys.SetValue(d*512+q,p[d]);',
     '            u.ys.SetValue(d*512+q,p[d]); ++g_c4.ys_set;'),
    ('        RadiusCellLoad<DD,FP16>(u,a.x,st,len);',
     '        ++g_c4.grp_slab;\n        RadiusCellLoad<DD,FP16>(u,a.x,st,len);'),
    ('        int end = used+(int)count;',
     '        g_c4.grp_cand += (long long)count;\n        int end = used+(int)count;'),
    ('            if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }',
     '            ++g_c4.flush; g_c4.flush_al += used;\n'
     '            if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }'),
    ('        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;\n'
     '        for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }\n'
     '    }\n}',
     '        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;\n'
     '        int64_t cf=u.counts.GetValue(q);\n'
     '        g_c4.tail_fill += a.k-cf;\n'
     '        for (int64_t j=cf; j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }\n'
     '    }\n    c4g_end();\n}'),
    # --- Exact：精确复核
    ('                                      int first, int nq, int used) {\n    const int al = (used+63)&~63;',
     '                                      int first, int nq, int used) {\n    const int al = (used+63)&~63;\n'
     '    ++g_c4.ex_calls; g_c4.ex_al += al; c4e_beg();'),
    ('        int count = u.counts.GetValue(q);\n        if (count == a.k) { continue; }',
     '        ++g_c4.exq; int count = u.counts.GetValue(q);\n        if (count == a.k) { ++g_c4.ex_skip; continue; }'),
    ('        if (count == 0 && (int)nh >= (int)a.k && a.k <= 256) {',
     '        if (count == 0 && (int)nh >= (int)a.k && a.k <= 256) { ++g_c4.fast_gate;'),
    ('            if (ok) {\n                Duplicate(u.i32, (int32_t)i, kk);',
     '            if (ok) {\n                ++g_c4.fast_ok;\n                Duplicate(u.i32, (int32_t)i, kk);'),
    ('        for (int j=0; j<(int)nh && count<a.k; ++j) {',
     '        g_c4.nh_total += (long long)nh; ++g_c4.hitloop;\n        for (int j=0; j<(int)nh && count<a.k; ++j) {'),
    ('            a.o1[i*a.k+count] = id;',
     '            a.o1[i*a.k+count] = id; ++g_c4.hit_store; ++g_qhit[i];'),
    ('        for (int d=0; d<DD; ++d) { u.plane(d).SetValue(j, p[d]); }',
     '        ++g_c4.tailp;\n        for (int d=0; d<DD; ++d) { u.plane(d).SetValue(j, p[d]); }'),
    ('    return pending;',
     '    c4e_end(); g_c4.pend += pending;\n    return pending;'),
    ('        int64_t i = epoch + u.rows.GetValue(first+q);',
     '        int64_t i = epoch + u.rows.GetValue(first+q); g_qal[i] += (unsigned)al;'),
]


def instrument(core):
    for a, p in ANCHORS:
        n = core.count(a)
        assert n == 1, 'anchor x%d: %r' % (n, a[:70])
        core = core.replace(a, p)
    return core


def compose(tag='c4', inst=True):
    core = SIM.extract_core(KERNEL)
    if inst:
        core = instrument(core)
    with io.open(AB.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = ['// rowcov-c4 自动生成，勿手改（build/cb01/rowcov/probe_c4.py）',
             SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF, shim, 'using namespace AscendC;',
             GLOBALS, '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUT, '_tu_%s.cpp' % tag)
    if not os.path.isdir(OUT):
        os.makedirs(OUT)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUT, '_c4_%s.exe' % tag)
    t0 = time.time()
    r = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        sys.stderr.write((r.stdout or '') + (r.stderr or ''))
        raise SystemExit('compile fail')
    print('[compile] %s  %.1f s' % (exe, time.time() - t0))
    return exe


# ---------------------------------------------------------------- 判题 c4 形状
M4, N4, K4 = 25757, 20000, int(os.environ.get('C4_K', '64'))
H4 = 37.0
# 负对照：C4_K=8 ⇒ h(37) > k ⇒ 收满 k 一定会发生。用来证明"提前收工"的计数器
# 真的会变红（若它仍恒 0，说明仪器坏了，而不是判题密度低）。输出另存 last_k<k>.json。


def build_case(r):
    return P.uniform_case('c4judge', N4, M4, 2, K4, r, dtype='f32', bx=1, by=1, half=400)


def calib(r0=17.1, h=H4):
    """h ∝ r²（点云不动）⇒ 由一次 17.1 的读数反解出 h=37 的 r。"""
    import math
    c = build_case(r0)
    h0 = float(P.hits_per_query(c.x, c.y, c.r, dtype='f32').mean())
    return r0 * math.sqrt(h / h0), h0


def parse(err):
    cores = []
    for ln in (err or '').split('\n'):
        if ln.startswith('C4 bid='):
            d = {}
            for kv in ln.split()[1:]:
                a, b = kv.split('=')
                if ',' in b:
                    d[a] = [int(x) for x in b.split(',')]
                else:
                    d[a] = int(b)
            cores.append(d)
    return cores


def s(cores, key):
    return sum(c.get(key, 0) for c in cores)


def run(exe, case, bn, tag='c4'):
    outp = os.path.join(OUT, '_out_%s.txt' % tag)
    t0 = time.time()
    raw, err = AB.run(exe, case, outp, bn)
    dt = time.time() - t0
    return parse(err), raw, err, dt


def main():
    act = sys.argv[1] if len(sys.argv) > 1 else 'run'
    r4, h0 = calib()
    case = build_case(r4)
    import numpy as np
    hs = P.hits_per_query(case.x, case.y, case.r, dtype='f32')
    print('fixture m=%d n=%d k=%d D=2 f32 r=%.3f (由 r0=17.1 的 h0=%.1f 反解)  '
          'h: mean=%.2f max=%d  P(h>=k)=%.4f%%  geom块数=ceil(n/2048)=%d'
          % (M4, N4, K4, r4, h0, hs.mean(), hs.max(), 100.0 * (hs >= K4).mean(), (N4 + 2047) // 2048))
    if act in ('ab', 'all'):
        ea = compose('c4a', True)
        ca, _, _, _ = run(ea, case, 40, 'c4a')
        eb = compose('c4b', False)
        _, _, _, _ = run(eb, case, 40, 'c4b')
        ba = io.open(os.path.join(OUT, '_out_c4a.txt'), 'rb').read()
        bb = io.open(os.path.join(OUT, '_out_c4b.txt'), 'rb').read()
        print('[A/B] 插桩 vs 未插桩：%d B vs %d B  %s'
              % (len(ba), len(bb), 'IDENTICAL' if ba == bb else 'DIFF'))
    if act in ('run', 'all'):
        exe = compose('c4')
        cores, raw, err, dt = run(exe, case, 40, 'c4')
        if not cores:
            print(err[-3000:])
            raise SystemExit('no C4 lines')
        m = M4
        q = m / 40.0
        print('核数=%d  Σcoreq=%d (m=%d)  qcells=%d arm_taken=%d GridScan 调用=%d gate_reject=%d'
              % (len(cores), s(cores, 'coreq'), m, s(cores, 'qcells'), s(cores, 'arm_taken'),
                 s(cores, 'grid_calls'), s(cores, 'gate_reject')))
        rows = dict(slab=s(cores, 'rows_slab'), sel=s(cores, 'rows_sel'), hit=s(cores, 'rows_hit'),
                    calls=s(cores, 'rows_calls'))
        print('Rows: 调用=%d slab=%d 选中查询/核合计=%d 命中行=%d'
              % (rows['calls'], rows['slab'], rows['sel'], rows['hit']))
        print('Group: 调用=%d slab=%d 候选点=%d flush=%d Σal=%d loadp=%d ys.SetValue=%d tail_fill=%d'
              % (s(cores, 'grp_calls'), s(cores, 'grp_slab'), s(cores, 'grp_cand'), s(cores, 'flush'),
                 s(cores, 'flush_al'), s(cores, 'grp_loadp'), s(cores, 'ys_set'), s(cores, 'tail_fill')))
        print('Exact: 调用=%d 查询遍=%d skip=%d Σal=%d Σnh=%d hitloop=%d 命中存=%d fast_gate=%d fast_ok=%d'
              % (s(cores, 'ex_calls'), s(cores, 'exq'), s(cores, 'ex_skip'), s(cores, 'ex_al'),
                 s(cores, 'nh'), s(cores, 'hitloop'), s(cores, 'hit_store'),
                 s(cores, 'fast_gate'), s(cores, 'fast_ok')))
        names = ['vec', 'cmp', 'gmsk', 'gath', 'dcc', 'get', 'set', 'bar', 'getgm']
        for z, lab in ((0, 'QCELLS 总'), (1, 'Rows'), (2, 'Group总(含Exact)'), (3, 'Exact')):
            tot = [sum(c['P%d' % z][i] for c in cores) for i in range(9)]
            print('  %-16s %s' % (lab, '  '.join('%s=%d(%.2f/q)'
                  % (n, v, v / q) for n, v in zip(names, tot))))
        grp = [sum(c['P2'][i] - c['P3'][i] for c in cores) for i in range(9)]
        print('  %-16s %s' % ('Group自身', '  '.join('%s=%d(%.2f/q)' % (n, v, v / q)
                                                     for n, v in zip(names, grp))))
        cls = [sum(c['cls'][i] for c in cores) for i in range(4)] if 'cls' in cores[0] else []
        hist = {}
        for ln in (err or '').split('\n'):
            if ln.startswith('C4H ') and ' cls=' in ln:
                d = {}
                for kv in ln.split()[2:]:
                    a, b = kv.split('=')
                    d[a] = [int(x) for x in b.split(',')]
                for kk in d:
                    hist.setdefault(kk, [0] * len(d[kk]))
                    for i, v in enumerate(d[kk]):
                        hist[kk][i] += v
        print('  直方图 cls(每查询被分类次数 0/1/2/3+) =', hist.get('cls'))
        print('  直方图 al(该查询复核时扫的候选 lane: 0/≤256/≤512/≤1024/>1024) =', hist.get('al'))
        print('  直方图 hit(0/1-15/16-31/32-47/48-63/≥64) =', hist.get('hit'))
        print('  用时 %.2f s（不含意义，仅参考）' % dt)
        import json
        outn = 'last.json' if K4 == 64 else ('last_k%d.json' % K4)
        with io.open(os.path.join(OUT, outn), 'w', encoding='utf-8', newline='\n') as f:
            json.dump({'m': M4, 'n': N4, 'k': K4, 'r': r4, 'half': 400, 'cores': cores,
                       'h_mean': float(hs.mean()), 'h_max': int(hs.max())}, f)
        if len(sys.argv) > 2 and sys.argv[2] == 'pc':
            for c in cores:
                print('   [bid=%2d] coreq=%d rows_sel=%d grp_cand=%d flush_al=%d exq=%d tail=%d'
                      % (c['bid'], c['coreq'], c['rows_sel'], c['grp_cand'], c['flush_al'],
                         c['exq'], c['tail_fill']))
        tot = dict(rows_hit=rows['hit'], rows_sel=rows['sel'])
        if tot['rows_sel'] != m:
            print('  ⚠️ Σ选中查询 = %d ≠ m = %d' % (tot['rows_sel'], m))


if __name__ == '__main__':
    main()
