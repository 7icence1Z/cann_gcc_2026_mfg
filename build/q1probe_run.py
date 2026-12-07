# -*- coding: utf-8 -*-
"""c6 `k=17` 档 Stage 6 真实 op 计数（本机 CPU 桩，bn=40 判题拓扑）。

不提交、不发炮：只在 `build/q1probe_out/` 下生成 TU / exe / 输出。
用法: python -X utf8 -B build/q1probe_run.py [--quick]
"""
import io
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as rs                                         # noqa: E402

ab = rs.ab
SIM = ab.SIM
PKG = 'v2330-q1probe'
OUTD = os.path.join(HERE, 'q1probe_out')
os.makedirs(OUTD, exist_ok=True)

PROBE_STUB = r'''
// ---- q1probe：Stage 6 op 计数（RADIUS_PROBE，只在本地 TU 里开）----
// 不用 thread_local 析构（MinGW emutls 实测会偶发丢一个线程的 dtor）：
// 首调用给每线程分配一个静态槽，计数直接写槽；dump 时汇总所有槽。
#define Q1_SLOT_MAX 64
static long long g_q1_slot[Q1_SLOT_MAX][2][16];   // [slot][0=cnt,1=sum][id]
static long long g_q1_nslot = 0;
static thread_local int g_q1_sid = -1;
inline void RadiusProbeHook(int id, int v) {
    int i = id - 78;
    if (i < 0 || i >= 16) { return; }
    if (g_q1_sid < 0) {
        int s = (int)__atomic_fetch_add(&g_q1_nslot, 1, __ATOMIC_RELAXED);
        if (s >= Q1_SLOT_MAX) { return; }
        g_q1_sid = s;
    }
    g_q1_slot[g_q1_sid][0][i] += 1;
    g_q1_slot[g_q1_sid][1][i] += v;
}
struct Q1Dump {
    ~Q1Dump() {
        const int ns = (int)((g_q1_nslot < Q1_SLOT_MAX) ? g_q1_nslot : Q1_SLOT_MAX);
        long long cnt[16]; long long sm[16];
        for (int i = 0; i < 16; ++i) { cnt[i] = 0; sm[i] = 0; }
        for (int s = 0; s < ns; ++s) {
            for (int i = 0; i < 16; ++i) {
                cnt[i] += g_q1_slot[s][0][i];
                sm[i] += g_q1_slot[s][1][i];
            }
        }
        for (int i = 0; i < 16; ++i) {
            if (cnt[i]) {
                fprintf(stderr, "PROBE id=%d cnt=%lld sum=%lld\n", 78 + i, cnt[i], sm[i]);
            }
        }
        fprintf(stderr, "PROBE slots=%lld\n", g_q1_nslot);
    }
} g_q1_dump;
'''


def build_exe(tag=''):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点不唯一: %s' % old[:60]
        drv = drv.replace(old, new)
    core = SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ 锚点命中 %d: %s' % (core.count(old), old[:60])
        core = core.replace(old, new)
    parts = [
        '// q1probe TU: pkg=%s  (RADIUS_PROBE 只在本地开)' % PKG,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        '#define RADIUS_PROBE 1',
        rs.DECL,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE, rs.SHIMTXT,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        PROBE_STUB,
        core,
        rs.RUNTIME,
        drv + rs.DUMP,
    ]
    tu = os.path.join(OUTD, '_tu_%s%s.cpp' % (PKG, tag))
    exe = os.path.join(OUTD, '_%s%s.exe' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe, dt, tu


# name, n, m, d, k, r, dtype
CASES = [
    ('c6-k17-m43264-n6k', 6000, 43264, 2, 17, 6.0, 'f32'),   # 形状真源点估计（shapetruth HARD）
    ('c6-k17-m43264-n8k', 8192, 43264, 2, 17, 6.0, 'f32'),   # n 上沿
    ('c6-k17-m43008-n8k', 8192, 43008, 2, 17, 6.0, 'f32'),   # m 分箱下沿
    ('c6-k17-m20480-n8k', 8192, 20480, 2, 17, 6.0, 'f32'),   # 审计 §2.4 的假设值
    ('c6-k17-m12288-n8k', 8192, 12288, 2, 17, 6.0, 'f32'),   # 刚过 stg 阈
    ('c6-k17-m8192-n8k',  8192,  8192, 2, 17, 6.0, 'f32'),   # kScal 对照（Stage 6 应 0 次）
    ('c6-k17-m4320-n6k',  6000,  4320, 2, 17, 6.0, 'f32'),   # kScal 对照（审计隐含的 m）
    ('c6-k16-m43264-n8k', 8192, 43264, 2, 16, 6.0, 'f32'),   # kW=false 对照（Stage 6 应 0 次）
]


def main():
    quick = '--quick' in sys.argv
    exe, cdt, tu = build_exe()
    print('EXE %s  (build %.1fs)' % (os.path.relpath(exe, ROOT), cdt))
    rows = []
    for (name, n, m, d, k, r, dt) in CASES:
        if quick and name not in ('c6-k17-m43264-n6k', 'c6-k17-m4320-n6k'):
            continue
        case = ab.case_of(name, n, m, d, k, r, dtype=dt, half=400)[1]
        out = os.path.join(OUTD, '_%s.txt' % name)
        t0 = time.monotonic()
        raw, err = ab.run(exe, case, out, bn=40)
        rt = time.monotonic() - t0
        if raw is None:
            print('%-22s CRASH rt=%.1fs  %s' % (name, rt, (err or '')[-200:]))
            rows.append((name, n, m, d, k, None, None, err or 'CRASH'))
            continue
        ok, tag, det = rs.cmp_gold(raw, case)
        pr = {}
        slots = None
        st = rs.parse_all(err)
        for ln in err.split('\n'):
            if ln.startswith('PROBE '):
                kv = {}
                for it in ln[6:].split():
                    a, b = it.split('=')
                    kv[a] = int(b)
                if 'id' in kv:
                    pr[kv['id']] = (kv['cnt'], kv['sum'])
                elif 'slots' in kv:
                    slots = kv['slots']
        rows.append((name, n, m, d, k, ok, det, pr))
        print('%-22s n=%-5d m=%-6d k=%-2d %s  %s  csrok=%s slots=%s rt=%.1fs' % (
            name, n, m, k, 'PASS' if ok else 'FAIL', det,
            st.get('csrok'), slots, rt))
        for i in sorted(pr):
            print('   id=%-2d cnt=%-7d sum=%d' % (i, pr[i][0], pr[i][1]))
        sys.stdout.flush()
    # 落一份原始表
    with io.open(os.path.join(OUTD, 'probe_raw.txt'), 'w', encoding='utf-8', newline='\n') as f:
        for r in rows:
            f.write(repr(r) + '\n')
    print('WROTE', os.path.join(OUTD, 'probe_raw.txt'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
