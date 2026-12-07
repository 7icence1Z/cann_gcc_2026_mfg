# -*- coding: utf-8 -*-
# =====================================================================
# [v2429_probe] `v2429-csrilv` 的机制兑现证明（判题拓扑 bn=40 + 插桩）
#
# 为什么必须有这个脚本（AGENTS §9 ⑳ + §0.5 第 20 例）：
#   `v2202_suite` 的 34 个用例里绝大多数是 `bn=1`，而本包改的是
#   `RadiusGlobalCSR` 的 `!spOK` 臂 —— 「每核几条查询 / 批大小 nb / 交错度 T」
#   这些东西在 `bn=1` 下**一次都不成立**。所以 34/34 全绿只等于「旧路自比旧路」。
#   本脚本做三件事：
#     ① 用**判题形状**（c6: n=5184,m=15232,k=17；c4: n=24025,m=7585,k=64）+ `bn=40`
#        真跑 `RadiusGlobalCSR`，用 `-DRADIUS_PROBE` + 自带 `RadiusProbeHook` 统计
#        **实际交错度 T**、真交错（T>1）组数、走交错臂的查询数、每核 nq（Σ==m 校验）；
#     ② **逐字节**三方对拍：本包(TM=16) vs 本包(强制 TM=1) vs 父包 `v2335-us4-fma`
#        ⇒ 同时证明「T>1 不改任何输出位」与「T==1 逐位退化成父包」；
#     ③ 打印 40 核的 ok 计数与每核查询数（分区均衡）。
#
# 用法：
#   python -B build/v2429_probe.py
#
# 不改任何冻结文件：只 import `build/v2202_suite/run_suite.py` 里的常量/补丁表，
# 在**自己的** `build/v2429_probe_out/` 里生成 TU / exe / dump。
# =====================================================================
import io
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SUITE = os.path.join(HERE, 'v2202_suite')
OUTD = os.path.join(HERE, 'v2429_probe_out')
PKG = 'v2429-csrilv'
PARENT = 'v2335-us4-fma'

sys.path.insert(0, SUITE)
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import ab2dt as ab          # noqa: E402
import run_suite as rs      # noqa: E402  （只取常量/补丁表，不跑它的 main）

if not os.path.isdir(OUTD):
    os.makedirs(OUTD)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# ---------------------------------------------------------------------------
# 探针钩子：40 线程并发 ⇒ 原子累加。id 空间 0..63（内核既有 id 最大 36）。
# ---------------------------------------------------------------------------
HOOK = r'''
// ---- [v2429_probe] 探针钩子（40 核伪并发 ⇒ 原子累加；id 0..63）----
static long long g_prb_sum[64];
static long long g_prb_cnt[64];
static long long g_prb_max[64];
static long long g_prb_min[64];
inline void RadiusProbeHook(int id, int v) {
    if ((id < 0) || (id >= 64)) { return; }
    __atomic_fetch_add(&g_prb_sum[id], (long long)v, __ATOMIC_RELAXED);
    __atomic_fetch_add(&g_prb_cnt[id], 1, __ATOMIC_RELAXED);
    long long cur = __atomic_load_n(&g_prb_max[id], __ATOMIC_RELAXED);
    while (((long long)v > cur) &&
           !__atomic_compare_exchange_n(&g_prb_max[id], &cur, (long long)v, false,
                                        __ATOMIC_RELAXED, __ATOMIC_RELAXED)) { }
    cur = __atomic_load_n(&g_prb_min[id], __ATOMIC_RELAXED);
    while (((cur == 0) || ((long long)v < cur)) &&
           !__atomic_compare_exchange_n(&g_prb_min[id], &cur, (long long)v, false,
                                        __ATOMIC_RELAXED, __ATOMIC_RELAXED)) { }
}
'''

DUMP2 = r'''
namespace { struct V2429Dump { ~V2429Dump() {
    fprintf(stderr, "ILV nq_sum=%lld nq_cnt=%lld nq_max=%lld nq_min=%lld "
                    "T_cnt=%lld T_sum=%lld T_max=%lld T_min=%lld Tilv=%lld "
                    "csrok=%lld csrno=%lld spok=%lld poolg=%lld\n",
        g_prb_sum[42], g_prb_cnt[42], g_prb_max[42], g_prb_min[42],
        g_prb_cnt[40], g_prb_sum[40], g_prb_max[40], g_prb_min[40], g_prb_sum[41],
        g_v2202_csr_ok, g_v2202_csr_no, g_v2202_spok, g_v2202_poolg);
} } g_v2429_dump; }
'''


def build(pkg, tag, probe, tm1=False):
    """按 `run_suite.build_exe` 的同一套拼接顺序生成 TU，但可选插桩 / 强制 TM=1。"""
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点不唯一: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg,
                                            'op_kernel', 'radius.cpp'))
    if probe:
        for old, new in rs.INJ:
            assert core.count(old) == 1, 'INJ 锚点命中 %d 次: %s' % (core.count(old), old[:60])
            core = core.replace(old, new)
        if tm1:
            assert core.count('csrIlvTM = 16') == 1, 'TM 锚点不唯一'
            core = core.replace('csrIlvTM = 16', 'csrIlvTM = 1')
    parts = [
        '// 自动生成，勿手改（build/v2429_probe.py）  pkg=%s probe=%d tm1=%d' % (pkg, probe, tm1),
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        rs.DECL,
    ]
    if probe:
        parts += ['#define RADIUS_PROBE 1', HOOK]
    parts += [
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE, rs.SHIMTXT,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + rs.DUMP + (DUMP2 if probe else ''),
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    dt = time.monotonic() - t0
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    return exe, dt


def parse_ilv(err):
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('ILV ', 'SORT '):
            if not ln.startswith(pre):
                continue
            for it in ln[len(pre):].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        d[kv[0]] = int(kv[1])
                    except ValueError:
                        pass
    return d


def shape_cases():
    # 判题形状（`build/ARM_TRUTH_1204.md` + `build/laneprobe.py` L114-115 的同一组数）
    return [
        ('c6-judge', dict(n=5184, m=15232, d=2, k=17, r=6.0, dt='f32', hf=400)),
        ('c4-judge', dict(n=24025, m=7585, d=2, k=64, r=6.0, dt='f32', hf=400)),
    ]


def main(argv):
    print('=' * 112)
    print('[v2429_probe] 判题拓扑 bn=40 机制兑现 + 三方逐字节对拍')
    print('  包: %s（TM=16）/ %s（强制 TM=1）/ 父包 %s' % (PKG, PKG, PARENT))
    print('=' * 112)

    exeA, dtA = build(PKG, 'tm16', probe=True)
    exeB, dtB = build(PKG, 'tm1', probe=True, tm1=True)
    exeP, dtP = build(PARENT, 'par', probe=False)
    print('编译: A(本包 TM=16) %.2f s / B(强制 TM=1) %.2f s / P(父包) %.2f s' % (dtA, dtB, dtP))

    rows = shape_cases()
    okall = True
    for name, sp in rows:
        bn = sp.get('bn', 40)
        kw = dict(n=sp['n'], m=sp['m'], d=sp['d'], k=sp['k'], r=sp['r'],
                  dtype=sp['dt'], half=sp['hf'], bx=sp.get('bx', 1), by=sp.get('by', 1))
        c = ab.case_of(name, **kw)[1]
        outA = os.path.join(OUTD, '%s_A.txt' % name)
        outB = os.path.join(OUTD, '%s_B.txt' % name)
        outP = os.path.join(OUTD, '%s_P.txt' % name)
        rawA, errA = ab.run(exeA, c, outA, bn)
        rawB, errB = ab.run(exeB, c, outB, bn)
        rawP, errP = ab.run(exeP, c, outP, bn)
        st = parse_ilv(errA)
        cmpAP = 'CRASH' if (rawA is None or rawP is None) else (
            'OK' if rawA == rawP else 'DIFF')
        cmpAB = 'CRASH' if (rawA is None or rawB is None) else (
            'OK' if rawA == rawB else 'DIFF')
        cmpBP = 'CRASH' if (rawB is None or rawP is None) else (
            'OK' if rawB == rawP else 'DIFF')
        ok = (cmpAP == 'OK') and (cmpAB == 'OK') and (cmpBP == 'OK') and (rawA is not None)
        okall = okall and ok
        nq_sum, nq_cnt = st.get('nq_sum', 0), st.get('nq_cnt', 0)
        print('-' * 112)
        print('%-26s bn=%-2d  三方对拍 A/P=%s A/B=%s B/P=%s  ⇒ %s' % (
            name, bn, cmpAP, cmpAB, cmpBP, 'OK' if ok else '**FAIL**'))
        print('    ok 核数 %d/40（csrno=%d，spOK 次数=%d，poolG=%d）' % (
            st.get('csrok', 0), st.get('csrno', 0), st.get('spok', 0), st.get('poolg', 0)))
        print('    每核查询 nq: Σ=%d（期望 m=%d）核数=%d  min=%d max=%d' % (
            nq_sum, sp['m'], nq_cnt, st.get('nq_min', 0), st.get('nq_max', 0)))
        print('    交错度 T : 组数=%d  ΣT=%d  T∈[%d, %d]  真交错(T>1)组数=%d' % (
            st.get('T_cnt', 0), st.get('T_sum', 0), st.get('T_min', 0),
            st.get('T_max', 0), st.get('Tilv', 0)))
        per = (st.get('T_cnt', 0) / float(nq_cnt)) if nq_cnt else 0.0
        print('    每核: 组数 %.1f  ΣT %.1f  走交错臂查询占 Σnq 的 %.2f%%' % (
            per, (st.get('T_sum', 0) / float(nq_cnt)) if nq_cnt else 0.0,
            100.0 * st.get('T_sum', 0) / float(max(nq_sum, 1))))
        if not ok:
            print('    └ stderr A: %s' % (errA or '')[-400:])
            print('    └ stderr P: %s' % (errP or '')[-400:])
    print('=' * 112)
    print('RESULT: %s' % ('PASS' if okall else 'FAIL'))
    return 0 if okall else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
