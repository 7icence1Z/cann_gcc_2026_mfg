# -*- coding: utf-8 -*-
# =====================================================================
# [v2606-c5fast] c5 逐阶段 op 普查（本地 40 线程 hostsim）
#
# 目的：把判题 c5 形态（fp16 / D=3 / K=64 / n=60000 / m=5120 / bn=40）
#   的 200.718 µs **按阶段拆开**，用 OPLAW 律 2′
#       po(al) = max(73 cycle, 0.036 * al)
#   给每一条依赖向量 op 定价，得到 Σ价 = 每核 cycle，再 ×40 核 / 1.8 GHz。
#
# 做法（不改任何语义，只在本地桩里加计数）：
#   1) `rs.DECL` 前置一个 thread_local 计量器 V6Acc（40 个核线程各一份，
#      线程退出时 destructor 打印 —— 不做跨线程原子加，避免 40 线程抢同一个
#      long long 丢数）；census 计数 V6Cnt 也只写本线程的槽。
#   2) `rs.SHIMBASE`（= research/2dtile/shim2dt.h）里每个向量 API 入口插
#      `V6V(count)` → 记 op 条数 + lane 数 + **按律 2′ 的价**；
#      `DataCopy/DataCopyPad` 记笔数与字节；`GetValue/SetValue` 记标量访问。
#   3) `rs.SHIMTXT`（= v2202_suite/shim_sort.h）里的 Sort32/MrgSort 各记 1 条
#      op（真机 Sort32 一次 = 32 元素/rep，价 ≈ 73 cycle 量级，与律 2′ 一致），
#      同时记 pair 数作交叉校核。
#   4) INJ：在 `RadiusGlobalCSR` 的 6 条阶段横幅后面插 `V6Stage(n)`，
#      并在格号/池长/spOK/批长/落盘点处插 `V6Cnt(id, v)`。
#
# 用法: python -X utf8 -B build/v2606_c5probe.py [包名] [--no-gold] [--r=0.1,2.0]
# 判据: 每用例 golden 必须 PASS（除 --no-gold）；打印逐阶段 vop/价/µs 与普查量。
# =====================================================================
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

_spec = importlib.util.spec_from_file_location(
    'rs2202', os.path.join(HERE, 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)
ab = rs.ab

OUTD = os.path.join(HERE, 'v2606_probe_out')
os.makedirs(OUTD, exist_ok=True)
rs.OUTD = OUTD
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

HZ = 1.8e9          # AIV 主频（与 OPLAW 的 73 cycle 口径同一台机器族；报告里写明）

# ---------------------------------------------------------------------------
# ① DECL：thread_local 计量器（放在 TU 最前面，早于 namespace AscendC）
# ---------------------------------------------------------------------------
V6DECL = r"""
#include <cstdio>
// 40 个核线程共享一份计数器：**全部走 __atomic_fetch_add**（host 桩，慢无所谓，只求不丢数）。
//   ⚠️ 不用 thread_local：mingw-w64 的 emutls 在 40 线程 + 动态初始化下实测会读到垃圾
//      （同一份二进制两次运行给出 1e17 量级的假读数），故改全局 + 原子加。
static long long g_v6_stage = 0;
static long long g_v6_vops[64], g_v6_lanes[64], g_v6_vcyc[64];
static long long g_v6_get[64], g_v6_set[64], g_v6_gmget[64];
static long long g_v6_dma[64], g_v6_dmab[64], g_v6_msk[64], g_v6_cmp[64];
static long long g_v6_srt[64], g_v6_srtp[64];
static long long g_v6_c[96], g_v6_cn[96];
static inline void V6A(long long *p, long long v) { __atomic_fetch_add(p, v, __ATOMIC_RELAXED); }
static inline long long V6P(long long n) {
    const double cc = 0.036 * (double)n;
    const long long ci = (long long)cc;
    return ci > 73 ? ci : 73;
}
static inline int V6S() { return (int)__atomic_load_n(&g_v6_stage, __ATOMIC_RELAXED); }
static inline void V6Stage(int k) { __atomic_store_n(&g_v6_stage, (long long)(k & 63), __ATOMIC_RELAXED); }
static inline void V6V(long long n) {
    const int s = V6S(); V6A(&g_v6_vops[s], 1); V6A(&g_v6_lanes[s], n); V6A(&g_v6_vcyc[s], V6P(n));
}
static inline void V6Get()   { V6A(&g_v6_get[V6S()], 1); }
static inline void V6Set()   { V6A(&g_v6_set[V6S()], 1); }
static inline void V6GmGet() { V6A(&g_v6_gmget[V6S()], 1); }
static inline void V6Dma(long long b) { const int s = V6S(); V6A(&g_v6_dma[s], 1); V6A(&g_v6_dmab[s], b > 0 ? b : 0); }
static inline void V6Mask()  { V6A(&g_v6_msk[V6S()], 1); }
static inline void V6Cmp()   { V6A(&g_v6_cmp[V6S()], 1); }
static inline void V6Sort(long long p) { const int s = V6S(); V6A(&g_v6_srt[s], 1); V6A(&g_v6_srtp[s], p); }
static inline void V6Cnt(int id, long long v) { V6A(&g_v6_c[id], v); V6A(&g_v6_cn[id], 1); }
struct V6Dump {
    ~V6Dump() {
        for (int s = 0; s < 64; ++s) {
            if (g_v6_vops[s] || g_v6_dma[s] || g_v6_get[s] || g_v6_set[s] || g_v6_gmget[s] || g_v6_srt[s]) {
                fprintf(stderr, "V6 s=%d v=%lld l=%lld c=%lld g=%lld S=%lld G=%lld d=%lld b=%lld m=%lld p=%lld k=%lld q=%lld\n",
                        s, g_v6_vops[s], g_v6_lanes[s], g_v6_vcyc[s], g_v6_get[s], g_v6_set[s],
                        g_v6_gmget[s], g_v6_dma[s], g_v6_dmab[s], g_v6_msk[s], g_v6_cmp[s],
                        g_v6_srt[s], g_v6_srtp[s]);
            }
        }
        for (int i = 0; i < 96; ++i) {
            if (g_v6_cn[i]) { fprintf(stderr, "V6C i=%d v=%lld n=%lld\n", i, g_v6_c[i], g_v6_cn[i]); }
        }
    }
};
static V6Dump g_v6_dump;
"""

# ---------------------------------------------------------------------------
# ② SHIMBASE 插桩（research/2dtile/shim2dt.h）
# ---------------------------------------------------------------------------
# (old, new, 期望命中次数)
SHIMP = [
    ('T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }',
     'T GetValue(uint32_t i) const { ++g_n_get; V6Get(); return p[i]; }', 1),
    ('void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }',
     'void SetValue(uint32_t i, T v) { ++g_n_set; V6Set(); p[i] = v; }', 1),
    ('T GetValue(uint32_t i) const { ++g_n_get_gm; return p[i]; }',
     'T GetValue(uint32_t i) const { ++g_n_get_gm; V6GmGet(); return p[i]; }', 1),
    ('inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec;',
     'inline void Duplicate(LocalTensor<T> dst, T v, uint32_t count) { ++g_n_vec; V6V((long long)count);', 1),
    ('T s, uint32_t count) { ++g_n_vec;',
     'T s, uint32_t count) { ++g_n_vec; V6V((long long)count);', 4),
    ('const LocalTensor<T> &b, uint32_t count) { ++g_n_vec;',
     'const LocalTensor<T> &b, uint32_t count) { ++g_n_vec; V6V((long long)count);', 3),
    ('    ++g_n_vec; ++g_n_cmp;',
     '    ++g_n_vec; ++g_n_cmp; V6V((long long)calCount); V6Cmp();', 1),
    ('    (void)srcMode; ++g_n_vec; ++g_n_gmsk;',
     '    (void)srcMode; ++g_n_vec; ++g_n_gmsk; V6V((long long)calCount); V6Mask();', 1),
    ('    ++g_n_vec; ++g_n_cvi;',
     '    ++g_n_vec; ++g_n_cvi; V6V((long long)calCount);', 1),
    ('inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {\n    (void)rm;',
     'inline void Cast(LocalTensor<float> dst, const LocalTensor<half> &src, RoundMode rm, int32_t count) {\n    (void)rm; ++g_n_vec; V6V((long long)count);', 1),
    ('inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {\n    (void)rm;',
     'inline void Cast(LocalTensor<half> dst, const LocalTensor<float> &src, RoundMode rm, int32_t count) {\n    (void)rm; ++g_n_vec; V6V((long long)count);', 1),
    ('    ++g_n_gath;   // 不并进 g_n_vec',
     '    ++g_n_gath; V6V((long long)count);   // 不并进 g_n_vec', 1),
    ('inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {\n    ++g_n_dcc; ++g_n_dc;',
     'inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {\n    ++g_n_dcc; ++g_n_dc; V6Dma((long long)count * (long long)sizeof(T));', 1),
    ('inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);',
     'inline void DataCopyPad(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {\n    V6Dma((long long)p.blockLen * (long long)p.blockCount);\n    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);', 1),
    ('inline void DataCopyPad(LocalTensor<T> dst, const GlobalTensor<T> &src,\n                        DataCopyExtParams p, DataCopyPadExtParams<T> pp) {\n    (void)pp;',
     'inline void DataCopyPad(LocalTensor<T> dst, const GlobalTensor<T> &src,\n                        DataCopyExtParams p, DataCopyPadExtParams<T> pp) {\n    (void)pp; V6Dma((long long)p.blockLen * (long long)p.blockCount);', 1),
]

# ③ SHIMTXT（v2202_suite/shim_sort.h）
SHIMT = [
    ('    V2202CntAdd(g_sort32_calls, 1);\n    ++g_n_vec;',
     '    V2202CntAdd(g_sort32_calls, 1);\n    ++g_n_vec; V6V(32LL * (long long)repeatTimes); V6Sort(32LL * (long long)repeatTimes);', 2),
    ('    V2202CntAdd(g_mrgsort_calls, 1);\n    ++g_n_vec;',
     '    V2202CntAdd(g_mrgsort_calls, 1);\n    ++g_n_vec; V6V(64); V6Sort(0);', 1),
    ('    (void)rm;\n    ++g_n_vec;\n    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }',
     '    (void)rm;\n    ++g_n_vec; V6V((long long)count);\n    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }', 1),
]

# ---------------------------------------------------------------------------
# ④ INJ：阶段标记 + 普查点（全部打在 RadiusGlobalCSR 内，锚点须唯一）
# ---------------------------------------------------------------------------
INJ = [
    ('    // ================= 阶段 1：本核点集 bbox（**8 段 × 16 点抽样**）→ bbox[bid] → sync#1 =================',
     '    // ================= 阶段 1：本核点集 bbox（**8 段 × 16 点抽样**）→ bbox[bid] → sync#1 =================\n'
     '    V6Stage(1);'),
    ('    // ================= 阶段 2：点直方图 + 查询直方图 → sync#2 =================',
     '    // ================= 阶段 2：点直方图 + 查询直方图 → sync#2 =================\n'
     '    V6Stage(2); V6Cnt(70, (long long)(p1 - p0)); V6Cnt(74, (long long)(q1 - q0));'),
    ('    // ================= 阶段 3：直方图归约 → 全局格表 + 本核偏移（40 核同值） =================',
     '    // ================= 阶段 3：直方图归约 → 全局格表 + 本核偏移（40 核同值） =================\n'
     '    V6Stage(3);'),
    ('    // ================= 阶段 4：点重排 + 查询重排 → sync#3 =================',
     '    // ================= 阶段 4：点重排 + 查询重排 → sync#3 =================\n'
     '    V6Stage(4); V6Cnt(71, (long long)(p1 - p0)); V6Cnt(72, (long long)(q1 - q0));'),
    ('    // ================= 阶段 5：按格处理（本核拥有 S/40 个实格）→ 出 out1 行 + cnt → sync#4 =================',
     '    // ================= 阶段 5：按格处理（本核拥有 S/40 个实格）→ 出 out1 行 + cnt → sync#4 =================\n'
     '    V6Stage(5);'),
    ('    // ================= 阶段 6：读本核行区间的 cnt → sync#5 → 写 out0 行 =================',
     '    // ================= 阶段 6：读本核行区间的 cnt → sync#5 → 写 out0 行 =================\n'
     '    V6Stage(6);'),
    ('        const int32_t qn  = qHi - qLo;                 // 本核在该格要处理的查询数',
     '        const int32_t qn  = qHi - qLo;                 // 本核在该格要处理的查询数\n'
     '        V6Stage(51); V6Cnt(60, (long long)qn); V6Cnt(61, 1);'),
    ('            if (!pfHit) {\n            for (int32_t s = 0; s < nsl; ++s) {',
     '            V6Stage(52);\n'
     '            if (!pfHit) {\n            for (int32_t s = 0; s < nsl; ++s) {'),
    ('            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }',
     '            V6Stage(54);\n'
     '            if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }\n'
     '            V6Stage(53);'),
    ('        const int32_t al64 = (used + 63) & ~63;   // CompareScalar/GatherMask 的 count 必须 64 对齐',
     '        V6Cnt(62, (long long)real); V6Cnt(63, (long long)((used + 63) & ~63));\n'
     '        V6Cnt(64, (long long)nsl); V6Cnt(65, 1);\n'
     '        const int32_t al64 = (used + 63) & ~63;   // CompareScalar/GatherMask 的 count 必须 64 对齐'),
    ('            const bool qsArm = qsWant && spCal && (spLeg96 != 0);',
     '            const bool qsArm = qsWant && spCal && (spLeg96 != 0);\n'
     '            V6Cnt(68, spOK ? 1 : 0); V6Cnt(69, qsArm ? 1 : 0);'),
    ('                    const int32_t w = nb * as;',
     '                    V6Cnt(66, (long long)nb); V6Cnt(67, 1);\n'
     '                    const int32_t w = nb * as;'),
    ('            pSJ[(uint32_t)dst] = fj;',
     '            V6Cnt(73, 1);\n'
     '            pSJ[(uint32_t)dst] = fj;'),
]

CASES = [
    # name, n, m, d, k, r, dtype, half, bn
    ('c5-d3k64-r010',  60000, 5120, 3, 64, 0.100, 'f16', 400, 40),
    ('c5-d3k64-r126',  60000, 5120, 3, 64, 0.126, 'f16', 400, 40),
    ('c5-d3k64-r200',  60000, 5120, 3, 64, 2.000, 'f16', 400, 40),
]


def parse_v6(err):
    """汇总所有线程的 V6/V6C 行（thread_local ⇒ 每线程一行）。"""
    st = {}
    cn = {}
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if ln.startswith('V6 '):
            d = {}
            for it in ln[3:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        d[kv[0]] = int(kv[1])
                    except ValueError:
                        pass
            s = d.get('s', -1)
            if s < 0:
                continue
            t = st.setdefault(s, {k: 0 for k in d if k != 's'})
            for k, v in d.items():
                if k != 's':
                    t[k] = t.get(k, 0) + v
        elif ln.startswith('V6C i='):
            d = {}
            for it in ln[4:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    try:
                        d[kv[0]] = int(kv[1])
                    except ValueError:
                        pass
            i = d.get('i', -1)
            if i < 0:
                continue
            t = cn.setdefault(i, {'v': 0, 'n': 0})
            t['v'] += d.get('v', 0)
            t['n'] += d.get('n', 0)
    return st, cn


NAMES = {1: 'S1 bbox', 2: 'S2 hist', 3: 'S3 prefix', 4: 'S4 scatter',
         5: 'S5 cell', 51: 'S5.1 setup', 52: 'S5.2 pooldma', 54: 'S5.4 sort', 53: 'S5.3 queries',
         6: 'S6 writeback'}


def report(pkg, name, st, cn, wall, okmsg, bn=40):
    print('-' * 118)
    print('%s  %s   golden=%s   (wall %.2f s)' % (pkg, name, okmsg, wall))
    print('%-12s %7s %10s %10s %8s %7s %7s %7s %7s %7s %8s' % (
        'stage', 'vops', 'lanes', 'cyc', 'cyc/op', 'us', 'UBget', 'UBset', 'GMget', 'DMA', 'DMA KB'))
    tot = 0
    for s in sorted(st):
        d = st[s]
        cyc = d['c'] / bn              # 每核
        tot += cyc
        us = cyc / HZ * 1e6
        print('%-12s %7.1f %10.0f %10.0f %8.1f %7.1f %7.1f %7.1f %7.1f %7d %8.0f' % (
            NAMES.get(s, 'S%d' % s), d.get('v', 0) / bn, d.get('l', 0) / bn, cyc,
            (cyc / (d['v'] / bn)) if d.get('v') else 0.0, us,
            d.get('g', 0) / bn, d.get('S', 0) / bn, d.get('G', 0) / bn, d.get('d', 0) / bn,
            d.get('b', 0) / 1024.0 / bn))
    print('%-12s %7s %10s %10.0f %8s %7.1f    (per core, 1 op = max(73, .036*lanes))' % (
        'TOTAL', '', '', tot, '', tot / HZ * 1e6))
    keys = [(40, 'gx'), (41, 'gy'), (42, 'gz'), (43, 'S'),
            (70, 'npt'), (74, 'nqt'), (71, 'npt4'), (72, 'nqt4'),
            (60, 'sum qn'), (61, 'cells'), (62, 'sum real'), (63, 'sum al64'), (64, 'sum nsl'),
            (65, 'ncell2'), (68, 'spOK'), (69, 'qsArm'),
            (66, 'sum nb'), (67, 'batches'), (73, 'GM stores')]
    out = []
    for i, nm in keys:
        if i in cn:
            out.append('%s=%.3g/%d' % (nm, cn[i]['v'] / max(1, cn[i]['n']), cn[i]['n']))
    if out:
        print('  census(mean/count): ' + '  '.join(out))


def main(argv):
    pkg = [a for a in argv[1:] if not a.startswith('-')]
    pkg = pkg[0] if pkg else 'v2597-c3vec'
    rlist = None
    for a in argv[1:]:
        if a.startswith('--r='):
            rlist = [float(x) for x in a[4:].split(',') if x]
    gold = '--no-gold' not in argv
    keep = [c for c in CASES if (rlist is None or any(abs(c[5] - r) < 1e-9 for r in rlist))]

    # ① DECL / SHIMBASE / SHIMTXT 打桩
    rs.DECL = V6DECL + rs.DECL
    sb = rs.SHIMBASE
    for old, new, cnt in SHIMP:
        assert sb.count(old) == cnt, 'SHIM 锚点 %d/%d: %s' % (sb.count(old), cnt, old[:64])
        sb = sb.replace(old, new)
    rs.SHIMBASE = sb
    stx = rs.SHIMTXT
    for old, new, cnt in SHIMT:
        assert stx.count(old) == cnt, 'SHIMT 锚点 %d/%d: %s' % (stx.count(old), cnt, old[:64])
        stx = stx.replace(old, new)
    rs.SHIMTXT = stx

    rs.INJ[0:0] = INJ
    exe, cdt = rs.build_exe(pkg, '_v2606probe')
    print('[v2606 probe] %s 编译 OK %.2f s' % (pkg, cdt))

    bad = 0
    for name, n, m, d, k, r, dt, hf, bn in keep:
        case = ab.case_of(name, n, m, d, k, r, dtype=dt, seed=(zlib.crc32(name.encode()) & 0xFFFF) + 7,
                          nohit=False, half=hf)
        c = case[1]
        out = os.path.join(OUTD, '%s_%s_b%d.txt' % (pkg, name, bn))
        import time
        t0 = time.monotonic()
        raw, err = ab.run(exe, c, out, bn)
        wall = time.monotonic() - t0
        if raw is None:
            print('%-16s CRASH %s' % (name, (err or '')[-300:]))
            bad += 1
            continue
        if gold:
            ok, msg, det = rs.cmp_gold(raw, c)
        else:
            ok, msg = True, 'SKIP'
        if not ok:
            print('%-16s FAIL %s %s' % (name, msg, det))
            bad += 1
        st, cn = parse_v6(err)
        if '--dump' in argv:
            v6 = [l.strip() for l in (err or '').split('\n') if l.strip().startswith('V6')]
            print('  raw V6 lines: %d' % len(v6))
            for l in v6[:14]:
                print('   | ' + l)
        report(pkg, name, st, cn, wall, ('PASS' if ok else 'FAIL'))
    print('=' * 118)
    print('RESULT: %s' % ('PASS' if bad == 0 else '%d FAIL' % bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
