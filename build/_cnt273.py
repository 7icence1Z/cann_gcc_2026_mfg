# -*- coding: utf-8 -*-
"""构造反例：在**可网格化的全部结构参数**上搜索 v273 的行归属不变量反例。

不变量（每一条都可被单点反例击倒）：
  I1 无漏槽      —— 每个输出槽恰好被某核写过
  I2 无重复写    —— 同一槽不会被两个核写
  I3 无共享行    —— 同一条**绝对** 64 B 缓存行只被一个核写过
  I4 无越界      —— [2E, 2E+8) 的哨兵不被改动
  I5 逐位一致    —— 按写者拼装的结果 == 单核结果
  I6 单核在该基址偏移下 == 对齐偏移下的单核结果（快路/慢路等价）
  I7 单核自身不漏槽

扫描格：m × k × bn × 8 个 int64 基址相位（off = 0,8,…,56），两种 seg 状态。
装置复用 `_acc_v273b.py` 的桩与文本注入（真实入口 `Process()`），只换驱动。
阳性对照：同一扫描格跑 `v202-faithful`，必须能报出 I3 反例（否则装置是瞎的）。
"""
import importlib.util
import os
import subprocess
import sys

BUILD = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BUILD)


def load_harness():
    p = os.path.join(BUILD, '_acc_v273b.py')
    spec = importlib.util.spec_from_file_location('accb', p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SWEEP_MAIN = r'''
// ===================== 穷举反例扫描器 =====================
static std::vector<int64_t> sref;
static std::vector<int> swcnt, swinner, slinew;
static std::vector<int64_t> swval;
static int64_t g_cnt[10];
static int64_t g_pr[10];
static const char *KN[10] = {"MISSING", "MULTI", "SHARED", "OOB", "DIFF", "REFMISS", "REFOFF",
                             "LOWPAR", "ALLSCAN", "X"};

static void rep(int t, int64_t m, int64_t k, int64_t bn, int64_t off, int64_t v) {
    ++g_cnt[t];
    if (g_pr[t] < 10) {
        ++g_pr[t];
        printf("WITNESS %-7s m=%lld k=%lld bn=%lld off=%lld E=%lld delta=%lld\n",
               KN[t], (long long)m, (long long)k, (long long)bn, (long long)off,
               (long long)(m * k), (long long)v);
    }
}

int main(int argc, char **argv) {
    const int mode = (argc > 1) ? atoi(argv[1]) : 0;
    g_D = 3; g_N = 200;
    g_BX = (mode == 1) ? 3 : 1;
    g_BY = g_BX;
    static const int64_t MS[] = {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,20,24,32,40,41,48,64,65};
    static const int64_t KS[] = {0,1,2,3,4,5,6,7,8,9,12,16,31};
    static const int64_t BNS[] = {1,2,3,4,5,7,8,11,13,16,20,24,32,40,41,48,64};
    const int NM = (int)(sizeof(MS) / sizeof(MS[0]));
    const int NK = (int)(sizeof(KS) / sizeof(KS[0]));
    const int NB = (int)(sizeof(BNS) / sizeof(BNS[0]));
    sref.assign((size_t)MAXSLOT, 0);
    swcnt.assign((size_t)MAXSLOT, 0);
    swinner.assign((size_t)MAXSLOT, -1);
    swval.assign((size_t)MAXSLOT, 0);
    slinew.assign((size_t)(MAXSLOT / 8 + 8), -1);
    for (int t = 0; t < 10; ++t) { g_cnt[t] = 0; g_pr[t] = 0; }
    int64_t points = 0, skipped = 0;
    g_arena.assign((size_t)(MAXSLOT + 32), 0);

    for (int im = 0; im < NM; ++im) {
        for (int ik = 0; ik < NK; ++ik) {
            g_M = MS[im]; g_K = KS[ik]; g_E = g_M * g_K;
            if (2 * g_E + 16 > MAXSLOT) { ++skipped; continue; }
            make_data(7); mk_tiling();
            set_shift(0); fill_sent(); g_scan = 0; run_core(1, 0);
            for (int64_t i = 0; i < 2 * g_E; ++i) { sref[(size_t)i] = g_out[i]; }
            {
                int64_t rm = 0;
                for (int64_t i = 0; i < 2 * g_E; ++i) { if (sref[(size_t)i] == SENT) { ++rm; } }
                if (rm) { rep(5, g_M, g_K, 1, 0, rm); }
            }
            for (int si = 0; si < 8; ++si) {
                const int64_t off = si * 8;
                set_shift(off);
                const int64_t baseline = (int64_t)(((uintptr_t)g_out) >> 6);
                fill_sent(); g_scan = 0; run_core(1, 0);
                {
                    int64_t d1 = 0, rm = 0;
                    for (int64_t i = 0; i < 2 * g_E; ++i) {
                        if (g_out[i] != sref[(size_t)i]) { ++d1; }
                        if (g_out[i] == SENT) { ++rm; }
                    }
                    if (rm) { rep(5, g_M, g_K, 1, off, rm); }
                    if (d1) { rep(6, g_M, g_K, 1, off, d1); }
                }
                for (int ib = 0; ib < NB; ++ib) {
                    const int64_t BN = BNS[ib];
                    std::fill(swcnt.begin(), swcnt.end(), 0);
                    std::fill(swinner.begin(), swinner.end(), -1);
                    std::fill(slinew.begin(), slinew.end(), -1);
                    int64_t oob = 0, active = 0, maxscan = 0;
                    for (int64_t bid = 0; bid < BN; ++bid) {
                        fill_sent(); g_scan = 0; run_core(BN, bid);
                        if (g_scan > maxscan) { maxscan = g_scan; }
                        for (int64_t i = 2 * g_E; i < 2 * g_E + 8; ++i) {
                            if (g_out[i] != CANARY) { ++oob; }
                        }
                        bool any = false;
                        for (int64_t i = 0; i < 2 * g_E; ++i) {
                            if (g_out[i] != SENT) {
                                ++swcnt[(size_t)i];
                                if (swcnt[(size_t)i] == 1) {
                                    swinner[(size_t)i] = (int)bid;
                                    swval[(size_t)i] = g_out[i];
                                }
                                any = true;
                            }
                        }
                        if (any) { ++active; }
                    }
                    int64_t missing = 0, multi = 0, diff = 0, shared = 0;
                    for (int64_t i = 0; i < 2 * g_E; ++i) {
                        if (swcnt[(size_t)i] == 0) { ++missing; }
                        if (swcnt[(size_t)i] > 1) { ++multi; }
                        const int64_t got = (swcnt[(size_t)i] == 1) ? swval[(size_t)i] : 0;
                        if (got != sref[(size_t)i]) { ++diff; }
                        if (swinner[(size_t)i] < 0) { continue; }
                        const int64_t ln = (int64_t)(((uintptr_t)(g_out + i)) >> 6) - baseline;
                        if (ln < 0 || ln >= (int64_t)slinew.size()) { continue; }
                        int &w = slinew[(size_t)ln];
                        if (w == -1) { w = swinner[(size_t)i]; }
                        else if (w != -2 && w != swinner[(size_t)i]) { w = -2; }
                    }
                    for (size_t ln = 0; ln < slinew.size(); ++ln) { if (slinew[ln] == -2) { ++shared; } }
                    int64_t lines_touched = 0;
                    for (size_t ln = 0; ln < slinew.size(); ++ln) {
                        if (slinew[ln] != -1) { ++lines_touched; }
                    }
                    if (BN > 1 && lines_touched > 1) {
                        const int64_t need = (BN < lines_touched) ? BN : lines_touched;
                        if (active < need) { rep(7, g_M, g_K, BN, off, active); }
                    }
                    if (g_M > 8 && maxscan >= g_M) { rep(8, g_M, g_K, BN, off, maxscan); }
                    if (oob)     { rep(3, g_M, g_K, BN, off, oob); }
                    if (missing) { rep(0, g_M, g_K, BN, off, missing); }
                    if (multi)   { rep(1, g_M, g_K, BN, off, multi); }
                    if (shared)  { rep(2, g_M, g_K, BN, off, shared); }
                    if (diff)    { rep(4, g_M, g_K, BN, off, diff); }
                    ++points;
                }
            }
        }
    }
    printf("GRID nm=%d nk=%d nb=%d phases=8 mode=%d skipped=%lld points=%lld\n",
           NM, NK, NB, mode, (long long)skipped, (long long)points);
    for (int t = 0; t < 10; ++t) { printf("COUNT %-8s %lld\n", KN[t], (long long)g_cnt[t]); }
    return 0;
}
'''


def build(accb, pkg, exe):
    body, _ = accb.extract(pkg)
    body = accb.instrument(body, pkg)
    prefix = accb.HARNESS_MAIN[:accb.HARNESS_MAIN.index('int main(')]
    cpp = os.path.join(BUILD, '_cnt273_%s.cpp' % pkg)
    with open(cpp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(accb.HARNESS_HEAD)
        f.write(body)
        f.write('\n')
        f.write(prefix)
        f.write(SWEEP_MAIN)
    inc = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel')
    r = subprocess.run(['g++', '-O2', '-std=c++17', '-I', inc, cpp, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr[:6000])
        raise SystemExit('编译失败：%s' % pkg)
    return cpp


def run(exe, mode):
    r = subprocess.run([exe, str(mode)], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if r.returncode != 0:
        raise SystemExit('运行失败 %s mode=%d: %s %s' % (exe, mode, r.stdout[-2000:], r.stderr[:2000]))
    grid, counts, wit = {}, {}, []
    for ln in r.stdout.strip().split('\n'):
        if ln.startswith('GRID '):
            for tok in ln.split()[1:]:
                a, _, v = tok.partition('=')
                grid[a] = v
        elif ln.startswith('COUNT '):
            parts = ln.split()
            counts[parts[1]] = int(parts[2])
        elif ln.startswith('WITNESS'):
            wit.append(ln)
    return grid, counts, wit


def main():
    accb = load_harness()
    pkgs = ['v202-faithful', 'v273-v202-lineowner']
    exes = {}
    for p in pkgs:
        exe = os.path.join(BUILD, '_cnt273_%s.exe' % p)
        cpp = build(accb, p, exe)
        exes[p] = exe
        print('编译 ok：%-22s → %s' % (p, os.path.basename(cpp)))

    KINDS = ['MISSING', 'MULTI', 'SHARED', 'OOB', 'DIFF', 'REFMISS', 'REFOFF',
             'LOWPAR', 'ALLSCAN']
    res = {}
    for p in pkgs:
        for mode in (0, 1):
            grid, counts, wit = run(exes[p], mode)
            res[(p, mode)] = (grid, counts, wit)

    print('\n扫描格（m × k × bn × 8 相位）：%s' % res[('v273-v202-lineowner', 0)][0])
    print('\n%-22s %3s %8s %8s %8s %7s %6s %8s %8s %7s %7s' %
          ('包', 'seg', 'points', '漏槽', '重复写', '共享行', '越界', '不一致', '单核漂移', '并行不足', '一核扫全'))
    print('-' * 108)
    for p in pkgs:
        for mode in (0, 1):
            grid, c, _ = res[(p, mode)]
            print('%-22s %3d %8s %8d %8d %8d %7d %8d %8d %7d %7d' % (
                p, mode, grid.get('points', '?'), c['MISSING'], c['MULTI'], c['SHARED'],
                c['OOB'], c['DIFF'], c['REFOFF'], c['LOWPAR'], c['ALLSCAN']))

    ok = True
    # 阳性对照：装置必须在 v202 上看见共享行，否则这次"零反例"是瞎的
    c202 = res[('v202-faithful', 0)][1]
    if c202['SHARED'] <= 0:
        print('\nFAIL 阳性对照失败：v202 在该扫描格上一条共享行都没报出 ⇒ 装置没有分辨力，结论不可用')
        ok = False
    else:
        print('\n阳性对照 ok：v202 在 %d 个格点上被报出共享行（装置能看见这个机制）' % c202['SHARED'])
    for mode in (0, 1):
        c = res[('v273-v202-lineowner', mode)][1]
        for k in KINDS:
            if c[k] != 0:
                print('FAIL v273 seg=%d 出现反例 %s = %d' % (mode, k, c[k]))
                ok = False

    for p in pkgs:
        for mode in (0, 1):
            for w in res[(p, mode)][2][:5]:
                print('  %-22s seg=%d %s' % (p, mode, w))

    print('\nRESULT: %s' % ('PASS（该扫描格上零反例）' if ok else 'FAIL（找到反例）'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
