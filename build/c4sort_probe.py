# -*- coding: utf-8 -*-
"""c4sort_probe：量 c4 到底走哪条路、标量插入排序真执行几次。

只读包、不改任何冻结文件；所有计数器都是 __atomic_fetch_add（40 核伪并发确定性）。
新增脚本（允许），不改 build/laneprobe.py、不改 build/v2202_suite/*。

用法：
  python -X utf8 -B build/c4sort_probe.py [包名]
"""
import io
import os
import subprocess
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS          # noqa: E402
import laneprobe as LP          # noqa: E402  （复用它的 shim 打补丁，绝不改它）

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2394-c4stage5'
BN = 40

DECL = (
    'static long long g4_sp_q = 0;      // spOK 臂实际处理的查询数\n'
    'static long long g4_sp_nhx = 0;    // spOK 臂 sum(nhx)（GatherMask 给出的命中数，未截断）\n'
    'static long long g4_sp_cnt = 0;    // spOK 臂 sum(min(nhx,kk))（真正写出去的槽数）\n'
    'static long long g4_sp_trunc = 0;  // spOK 臂里 nhx >= kk 的查询数（发生截断）\n'
    'static long long g4_sp_gt_al = 0;  // spOK 臂里 nhx > al 的查询数（不该发生）\n'
    'static long long g4_nonsp_q = 0;   // !spOK 臂查询数\n'
    'static long long g4_qsa = 0;       // qsArm(96-lane 向量小排序)查询数\n'
    'static long long g4_ss_q = 0;      // 标量插入排序查询数\n'
    'static long long g4_ss_scan = 0;   // 标量插入排序外层扫描 sum(nhx)\n'
    'static long long g4_ss_head = 0;   // 标量插入排序 cnt>=kk 分支的入口比较次数\n'
    'static long long g4_ss_cmp = 0;    // 标量插入排序 (rw[p-1] > jj) 比较次数\n'
    'static long long g4_ss_get = 0;    // 标量插入排序 rw.GetValue 次数\n'
    'static long long g4_ss_set = 0;    // 标量插入排序 rw.SetValue 次数\n'
    'static long long g4_bat = 0;       // 查询批数（(格,查询批) 对数）\n'
    'static long long g4_al_sum = 0;    // sum(al)\n'
    'static long long g4_al_max = 0;    // max(al)\n'
    'static long long g4_nh_hist[40] = {0};  // nhx 的 8-桶直方图（桶 = nhx>>3）\n'
    'static inline void g4_maxll(long long *p, long long v) {\n'
    '    long long o = __atomic_load_n(p, __ATOMIC_RELAXED);\n'
    '    while (o < v && !__atomic_compare_exchange_n(p, &o, v, 0,\n'
    '            __ATOMIC_RELAXED, __ATOMIC_RELAXED)) { }\n'
    '}\n'
)

DUMP = (
    '\nnamespace { struct C4SortDump { ~C4SortDump() {\n'
    '    fprintf(stderr, "C4S spq=%lld spnhx=%lld spcnt=%lld sptrunc=%lld spgtal=%lld "\n'
    '        "nonspq=%lld qsa=%lld ssq=%lld ssscan=%lld sshead=%lld sscmp=%lld "\n'
    '        "ssget=%lld ssset=%lld bat=%lld alsum=%lld almax=%lld\\n",\n'
    '        g4_sp_q, g4_sp_nhx, g4_sp_cnt, g4_sp_trunc, g4_sp_gt_al,\n'
    '        g4_nonsp_q, g4_qsa, g4_ss_q, g4_ss_scan, g4_ss_head, g4_ss_cmp,\n'
    '        g4_ss_get, g4_ss_set, g4_bat, g4_al_sum, g4_al_max);\n'
    '    fprintf(stderr, "C4H");\n'
    '    for (int i = 0; i < 40; ++i) { fprintf(stderr, " %lld", g4_nh_hist[i]); }\n'
    '    fprintf(stderr, "\\n");\n'
    '} } g_c4sort_dump; }\n'
)

# ---- 我自己的注入（锚点已在 core 文本里验过唯一）----
A_SP_TAIL = (
    '                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
    '                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }')
A_SP_TAIL_NEW = (
    '                            __atomic_fetch_add(&g4_sp_q, 1LL, __ATOMIC_RELAXED);\n'
    '                            __atomic_fetch_add(&g4_sp_nhx, (long long)nhx, __ATOMIC_RELAXED);\n'
    '                            __atomic_fetch_add(&g4_sp_cnt, (long long)cnt, __ATOMIC_RELAXED);\n'
    '                            if (nhx >= (int32_t)kk) { __atomic_fetch_add(&g4_sp_trunc, 1LL, __ATOMIC_RELAXED); }\n'
    '                            if (nhx > (int32_t)al) { __atomic_fetch_add(&g4_sp_gt_al, 1LL, __ATOMIC_RELAXED); }\n'
    '                            { int32_t hb = (nhx >> 3); if (hb > 39) { hb = 39; }\n'
    '                              __atomic_fetch_add(&g4_nh_hist[hb], 1LL, __ATOMIC_RELAXED); }\n'
    + A_SP_TAIL)

A_NONSP = (
    '                    for (int32_t tq = 0; tq < nb; ++tq) {\n'
    '                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
    '                    uint64_t nh = 0;')
A_NONSP_NEW = (
    '                    for (int32_t tq = 0; tq < nb; ++tq) {\n'
    '                        __atomic_fetch_add(&g4_nonsp_q, 1LL, __ATOMIC_RELAXED);\n'
    '                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
    '                    uint64_t nh = 0;')

A_QSA = '                    if (qsArm && (nhx > 0) && (nhx <= 96)) {'
A_QSA_NEW = ('                    if (qsArm && (nhx > 0) && (nhx <= 96)) {\n'
             '                        __atomic_fetch_add(&g4_qsa, 1LL, __ATOMIC_RELAXED);')

A_AL = 'const uint32_t al = (uint32_t)al64;   // [v2041] 排池长度 = 池长（不再写死 256）'
A_AL_NEW = ('__atomic_fetch_add(&g4_al_sum, (long long)al64, __ATOMIC_RELAXED);\n'
            '            g4_maxll(&g4_al_max, (long long)al64);\n'
            '            ' + A_AL)

A_W = 'const int32_t w = nb * as;'
A_W_NEW = ('const int32_t w = nb * as;\n'
           '                    __atomic_fetch_add(&g4_bat, 1LL, __ATOMIC_RELAXED);')

# 标量插入排序整块（L5339-L5359）逐字替换成**语义等价**的计数版：
#   `while (p > 0 && C) {...}`  ⇒  `while (p > 0) { 计数; if (!C) break; ... }`
A_SS = '''                    for (int32_t t = 0; t < nhx; ++t) {
                        const int32_t jj = (int32_t)RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t));
                        if (a.ignSame && (int64_t)jj == qi) { continue; }
                        if (cnt >= (int32_t)kk) {
                            if (jj >= rw.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }
                            int32_t p = (int32_t)kk - 1;
                            while (p > 0 && rw.GetValue((uint32_t)(p - 1)) > jj) {
                                rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));
                                --p;
                            }
                            rw.SetValue((uint32_t)p, jj);
                        } else {
                            int32_t p = cnt;
                            while (p > 0 && rw.GetValue((uint32_t)(p - 1)) > jj) {
                                rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));
                                --p;
                            }
                            rw.SetValue((uint32_t)p, jj);
                            ++cnt;
                        }
                    }'''

A_SS_NEW = '''                    __atomic_fetch_add(&g4_ss_q, 1LL, __ATOMIC_RELAXED);
                    __atomic_fetch_add(&g4_ss_scan, (long long)nhx, __ATOMIC_RELAXED);
                    for (int32_t t = 0; t < nhx; ++t) {
                        const int32_t jj = (int32_t)RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t));
                        if (a.ignSame && (int64_t)jj == qi) { continue; }
                        if (cnt >= (int32_t)kk) {
                            __atomic_fetch_add(&g4_ss_head, 1LL, __ATOMIC_RELAXED);
                            if (jj >= rw.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }
                            int32_t p = (int32_t)kk - 1;
                            while (p > 0) {
                                __atomic_fetch_add(&g4_ss_cmp, 1LL, __ATOMIC_RELAXED);
                                if (!(rw.GetValue((uint32_t)(p - 1)) > jj)) { break; }
                                rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));
                                __atomic_fetch_add(&g4_ss_get, 1LL, __ATOMIC_RELAXED);
                                __atomic_fetch_add(&g4_ss_set, 2LL, __ATOMIC_RELAXED);
                                --p;
                            }
                            rw.SetValue((uint32_t)p, jj);
                            __atomic_fetch_add(&g4_ss_set, 1LL, __ATOMIC_RELAXED);
                        } else {
                            int32_t p = cnt;
                            while (p > 0) {
                                __atomic_fetch_add(&g4_ss_cmp, 1LL, __ATOMIC_RELAXED);
                                if (!(rw.GetValue((uint32_t)(p - 1)) > jj)) { break; }
                                rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));
                                __atomic_fetch_add(&g4_ss_get, 1LL, __ATOMIC_RELAXED);
                                __atomic_fetch_add(&g4_ss_set, 2LL, __ATOMIC_RELAXED);
                                --p;
                            }
                            rw.SetValue((uint32_t)p, jj);
                            __atomic_fetch_add(&g4_ss_set, 1LL, __ATOMIC_RELAXED);
                            ++cnt;
                        }
                    }'''

MINE = [(A_SP_TAIL, A_SP_TAIL_NEW), (A_NONSP, A_NONSP_NEW), (A_QSA, A_QSA_NEW),
        (A_AL, A_AL_NEW), (A_W, A_W_NEW), (A_SS, A_SS_NEW)]

# 反事实：强制 spOK=false（只在本机 TU 里），看**若**走标量插入排序要付多少次比较。
FORCE_NOSP = (
    ('bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));',
     'bool spOK = false;   // [c4sort_probe] 反事实：强制走 !spOK 臂'))

CASES = [
    # name,                      n,     m,     d, k,  r,  dtype
    ('c4-n24025-m7585-k64-f32',  24025,  7585, 2, 64, 6.0, 'f32'),
    ('c4-n24025-m1280-k64-f32',  24025,  1280, 2, 64, 6.0, 'f32'),
    ('c6-n5184-m15232-k17-f32',   5184, 15232, 2, 17, 6.0, 'f32'),
]


def build_exe(pkg, sb, st, extra, tag):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        n = core.count(old)
        assert n == 1, 'RS.INJ 锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    for old, new in extra:
        n = core.count(old)
        assert n == 1, 'c4sort 锚点命中 %d 次: %s' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c4sort_probe.py)  pkg=%s tag=%s' % (pkg, tag),
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, LP.DECL4.replace('// [逐原语指令预算]', '// (laneprobe DECL4) [逐原语指令预算]'),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + RS.DUMP + DUMP,
    ]
    tu = os.path.join(RS.OUTD, '_tu_c4sort_%s_%s.cpp' % (pkg, tag))
    exe = os.path.join(RS.OUTD, '_c4sort_%s_%s.exe' % (pkg, tag))
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print((r.stdout or '') + (r.stderr or '')[-4000:])
        raise SystemExit('compile failed: %s' % tag)
    print('[build] %s  (%d B)' % (exe, os.path.getsize(exe)))
    return exe


def read_counts(err):
    d, hist = {}, None
    for ln in (err or '').split('\n'):
        if ln.startswith('C4S '):
            for it in ln[4:].split():
                kv = it.split('=', 1)
                if len(kv) == 2:
                    d[kv[0]] = int(kv[1])
        elif ln.startswith('C4H '):
            hist = [int(x) for x in ln[4:].split()]
    return d, hist


def run_all(exe, tag):
    print('\n===== %s =====' % tag)
    print('%-26s %-4s %8s %8s %8s %8s %8s %8s %8s' %
          ('case', 'ok', 'spq', 'spnhx', 'ssq', 'sscmp', 'ssget', 'nonspq', 'qsa'))
    for (nm, n, m, d, k, r, dt) in CASES:
        c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dt,
                       seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'c4sort_%s_%s.txt' % (tag, nm))
        raw2, err = ab.run(exe, c, out, BN)
        if raw2 is None:
            print('%-26s CRASH %s' % (nm, (err or '')[-200:]))
            continue
        ok, msg, det = RS.cmp_gold(raw2, c)
        cd, hist = read_counts(err)
        pa = RS.parse_all(err)
        print('%-26s %-4s %8d %8d %8d %8d %8d %8d %8d' %
              (nm, 'PASS' if ok else 'FAIL', cd.get('spq', -1), cd.get('spnhx', -1),
               cd.get('ssq', -1), cd.get('sscmp', -1), cd.get('ssget', -1),
               cd.get('nonspq', -1), cd.get('qsa', -1)))
        print('    每核: 查询=%s spOK查询=%s 标量排序查询=%s 标量比较=%s '
              'GatherMask条=%s poolg=%s csrok=%s csrno=%s'
              % (m / float(BN), cd.get('spq', 0) / float(BN), cd.get('ssq', 0) / float(BN),
                 cd.get('sscmp', 0) / float(BN), pa.get('gmsk'), pa.get('poolg'),
                 pa.get('csrok'), pa.get('csrno')))
        print('    批数 bat=%d (%.2f/核)  al: sum=%d max=%d 平均=%.1f  截断查询=%d  nhx>al=%d'
              % (cd.get('bat', 0), cd.get('bat', 0) / float(BN), cd.get('alsum', 0),
                 cd.get('almax', 0),
                 (cd.get('alsum', 0) / float(cd.get('bat', 1))) if cd.get('bat') else -1,
                 cd.get('sptrunc', 0), cd.get('spgtal', 0)))
        if cd.get('spq'):
            print('    spOK 臂：平均 nhx=%.2f  平均 cnt=%.2f  （k=%d）'
                  % (cd['spnhx'] / float(cd['spq']), cd['spcnt'] / float(cd['spq']), k))
        if cd.get('ssq'):
            print('    标量臂：平均扫描 nhx/查询=%.2f  平均比较/查询=%.2f  '
                  '平均 get/查询=%.2f  入口比较/查询=%.2f'
                  % (cd['ssscan'] / float(cd['ssq']), cd['sscmp'] / float(cd['ssq']),
                     cd['ssget'] / float(cd['ssq']), cd['sshead'] / float(cd['ssq'])))
        if hist:
            nz = [(i * 8, hist[i]) for i in range(len(hist)) if hist[i]]
            print('    nhx 直方图(桶下界:条数) %s'
                  % ' '.join('%d:%d' % (a, b) for a, b in nz))
        if not ok:
            print('    DIFF %s %s' % (msg, det))


def main():
    sb, st = LP.patch_shim()
    exe = build_exe(PKG, sb, st, MINE, 'normal')
    run_all(exe, 'normal')
    exe2 = build_exe(PKG, sb, st, MINE + [FORCE_NOSP], 'forcenosp')
    run_all(exe2, 'forcenosp（反事实：强制 !spOK）')


if __name__ == '__main__':
    main()
