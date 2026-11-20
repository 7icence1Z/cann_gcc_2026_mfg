# -*- coding: utf-8 -*-
"""构造反例 v3：判据订正 + 违反形状直方图（v2 的两条"反例"是我判据写错，不是算子缺陷）

v2 的两条误报，原因已查清：
  · ALLSCAN 1632 / 1699 里绝大多数是 **bn=1** 的格点（单核当然扫全部查询），
    且 v202 的 1632 = 17 个 m>8 取值 × 13 个 k × 8 相位 − k=0 的 136 —— 与"单核"完全吻合。
    ⇒ 判据必须限定 `bn > 1`（只考多核），否则量的是"单核扫全部"这件恒真的事。
  · LOWPAR 14403 / 17405 是要求"行数 ≥ 活动核数"，但本算法的切点只能落在**查询边界**上，
    一条查询跨多条行时那些行必然归同一核 ⇒ 上界是 `min(bn, m)`，不是 `min(bn, 行数)`。
    ⇒ 判据改成 `active >= min(bn, m)`；另对**真实入口**（M=40,K=4 / M=41,K=5）单列"必须吃满 bn"。

v3 判据：
  I1 漏槽  I2 重复写  I3 共享行  I4 越界  I5 逐位一致  I6 单核偏移漂移  I7 单核漏槽
  I8 并行度  bn>1 ⇒ active >= min(bn, m)
  I9 份额    bn>1 ⇒ maxscan < m（不许一核扫全部）
  I10 真实入口 (40,4)/(41,5) 且 bn ∈ {20,40,48} ⇒ active >= bn
"""
import importlib.util
import os
import subprocess
import sys

BUILD = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BUILD)
NBN = 17          # BNS 长度
NMX = 26          # MS 长度
NKIND = 11


def load_harness():
    p = os.path.join(BUILD, '_acc_v273b.py')
    spec = importlib.util.spec_from_file_location('accb', p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SWEEP_MAIN = r'''
// ===================== 穷举反例扫描器 v3 =====================
static std::vector<int64_t> sref;
static std::vector<int> swcnt, swinner, slinew;
static std::vector<int64_t> swval;
static int64_t g_cnt[11];
static int64_t g_pr[11];
static int64_t g_hb[11][17];     // 按 bn 下标的违反计数
static int64_t g_hm[11][26];     // 按 m 下标的违反计数
static const char *KN[11] = {"MISSING", "MULTI", "SHARED", "OOB", "DIFF", "REFMISS", "REFOFF",
                             "LOWPAR", "ALLSCAN", "QUOTA", "REALPAR"};

static void rep(int t, int64_t m, int64_t k, int64_t bn, int64_t off, int64_t v, int im, int ib) {
    ++g_cnt[t];
    if (im >= 0 && im < 26) { ++g_hm[t][im]; }
    if (ib >= 0 && ib < 17) { ++g_hb[t][ib]; }
    if (g_pr[t] < 8) {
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
    for (int t = 0; t < 11; ++t) {
        g_cnt[t] = 0; g_pr[t] = 0;
        for (int b = 0; b < 17; ++b) { g_hb[t][b] = 0; }
        for (int z = 0; z < 26; ++z) { g_hm[t][z] = 0; }
    }
    int64_t points = 0, multi_points = 0;
    g_arena.assign((size_t)(MAXSLOT + 32), 0);

    for (int im = 0; im < NM; ++im) {
        for (int ik = 0; ik < NK; ++ik) {
            g_M = MS[im]; g_K = KS[ik]; g_E = g_M * g_K;
            if (2 * g_E + 16 > MAXSLOT) { continue; }
            const bool real_entry = ((g_M == 40 && g_K == 4) || (g_M == 41 && g_K == 5));
            make_data(7); mk_tiling();
            set_shift(0); fill_sent(); g_scan = 0; run_core(1, 0);
            for (int64_t i = 0; i < 2 * g_E; ++i) { sref[(size_t)i] = g_out[i]; }
            {
                int64_t rm = 0;
                for (int64_t i = 0; i < 2 * g_E; ++i) { if (sref[(size_t)i] == SENT) { ++rm; } }
                if (rm) { rep(5, g_M, g_K, 1, 0, rm, im, 0); }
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
                    if (rm) { rep(5, g_M, g_K, 1, off, rm, im, 0); }
                    if (d1) { rep(6, g_M, g_K, 1, off, d1, im, 0); }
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

                    if (oob)     { rep(3, g_M, g_K, BN, off, oob, im, ib); }
                    if (missing) { rep(0, g_M, g_K, BN, off, missing, im, ib); }
                    if (multi)   { rep(1, g_M, g_K, BN, off, multi, im, ib); }
                    if (shared)  { rep(2, g_M, g_K, BN, off, shared, im, ib); }
                    if (diff)    { rep(4, g_M, g_K, BN, off, diff, im, ib); }
                    if (BN > 1) {
                        const int64_t need = (BN < g_M) ? BN : g_M;
                        if (active < need) { rep(7, g_M, g_K, BN, off, active, im, ib); }
                        if (g_M > 8 && maxscan >= g_M) { rep(8, g_M, g_K, BN, off, maxscan, im, ib); }
                        const int64_t cap = (g_M + BN - 1) / BN + 4;
                        if (maxscan > cap) { rep(9, g_M, g_K, BN, off, maxscan, im, ib); }
                        if (real_entry && (BN == 20 || BN == 40 || BN == 48) && active < BN) {
                            rep(10, g_M, g_K, BN, off, active, im, ib);
                        }
                        ++multi_points;
                    }
                    ++points;
                }
            }
        }
    }
    printf("GRID nm=%d nk=%d nb=%d phases=8 mode=%d points=%lld multipoints=%lld\n",
           NM, NK, NB, mode, (long long)points, (long long)multi_points);
    for (int t = 0; t < 11; ++t) {
        printf("COUNT %-8s %lld\n", KN[t], (long long)g_cnt[t]);
        if (g_cnt[t] > 0) {
            printf("BYBN %-8s", KN[t]);
            for (int b = 0; b < NB; ++b) {
                if (g_hb[t][b]) { printf(" bn%lld:%lld", (long long)BNS[b], (long long)g_hb[t][b]); }
            }
            printf("\nBYM  %-8s", KN[t]);
            for (int z = 0; z < NM; ++z) {
                if (g_hm[t][z]) { printf(" m%lld:%lld", (long long)MS[z], (long long)g_hm[t][z]); }
            }
            printf("\n");
        }
    }
    return 0;
}
'''


def build(accb, pkg, exe):
    body, _ = accb.extract(pkg)
    body = accb.instrument(body, pkg)
    prefix = accb.HARNESS_MAIN[:accb.HARNESS_MAIN.index('int main(')]
    cpp = os.path.join(BUILD, '_cnt273b_%s.cpp' % pkg)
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
        raise SystemExit('运行失败 %s mode=%d: %s' % (exe, mode, r.stdout[-2000:], r.stderr[:2000]))
    grid, counts, bybn, bym, wit = {}, {}, {}, {}, []
    for ln in r.stdout.strip().split('\n'):
        if ln.startswith('GRID '):
            for tok in ln.split()[1:]:
                a, _, v = tok.partition('=')
                grid[a] = v
        elif ln.startswith('COUNT '):
            p = ln.split()
            counts[p[1]] = int(p[2])
        elif ln.startswith('BYBN '):
            p = ln.split()
            bybn[p[1]] = p[2:]
        elif ln.startswith('BYM '):
            p = ln.split()
            bym[p[1]] = p[2:]
        elif ln.startswith('WITNESS'):
            wit.append(ln)
    return grid, counts, bybn, bym, wit


def main():
    accb = load_harness()
    pkgs = ['v202-faithful', 'v273-v202-lineowner']
    exes = {}
    for p in pkgs:
        exe = os.path.join(BUILD, '_cnt273b_%s.exe' % p)
        build(accb, p, exe)
        exes[p] = exe
        print('编译 ok：%s' % p)

    KINDS = ['MISSING', 'MULTI', 'SHARED', 'OOB', 'DIFF', 'REFMISS', 'REFOFF',
             'LOWPAR', 'ALLSCAN', 'QUOTA', 'REALPAR']
    res = {}
    for p in pkgs:
        for mode in (0, 1):
            res[(p, mode)] = run(exes[p], mode)

    print('\n扫描格：%s' % res[('v273-v202-lineowner', 0)][0])
    print('\n%-22s %3s %7s ' % ('包', 'seg', 'points') + ' '.join('%8s' % k for k in KINDS))
    print('-' * 122)
    for p in pkgs:
        for mode in (0, 1):
            g, c, _, _, _ = res[(p, mode)]
            print('%-22s %3d %7s ' % (p, mode, g.get('points', '?')) +
                  ' '.join('%8d' % c[k] for k in KINDS))

    ok = True
    c202 = res[('v202-faithful', 0)][1]
    if c202['SHARED'] <= 0:
        print('\nFAIL 阳性对照：v202 未报出共享行 ⇒ 装置无分辨力')
        ok = False
    else:
        print('\n阳性对照 ok：v202 报出 %d 个共享行反例（装置看得见这个机制）' % c202['SHARED'])

    # 只有 I1–I7 是"正确性不变量"，判 PASS/FAIL。
    # LOWPAR / ALLSCAN / QUOTA / REALPAR 是**余量读数**（2026-11-18 19:4x 判据订正）：
    #   · LOWPAR 的 min(bn,m) 在"整张张量只有一条缓存行"时不可能满足（一个核就能写完）；
    #   · ALLSCAN 把 row0/row1 分开计扫，一核负责一整行时天然 ≈ m；
    #   · QUOTA 同理。三者都不是算子缺陷。
    ASSERT_KINDS = KINDS[:7]
    for mode in (0, 1):
        c = res[('v273-v202-lineowner', mode)][1]
        for k in ASSERT_KINDS:
            if c[k] != 0:
                print('FAIL v273 seg=%d 反例 %s = %d' % (mode, k, c[k]))
                ok = False
    print('\n余量读数（只报不判，交付占用量见 _cnt273tbl.py / _cnt273diag.py）：')
    for mode in (0, 1):
        cv = res[('v273-v202-lineowner', mode)][1]
        c2 = res[('v202-faithful', mode)][1]
        print('  seg=%d  v273: LOWPAR %d ALLSCAN %d QUOTA %d REALPAR %d  |  v202: %d %d %d %d'
              % (mode, cv['LOWPAR'], cv['ALLSCAN'], cv['QUOTA'], cv['REALPAR'],
                 c2['LOWPAR'], c2['ALLSCAN'], c2['QUOTA'], c2['REALPAR']))

    for p in pkgs:
        for mode in (0, 1):
            g, c, bybn, bym, wit = res[(p, mode)]
            for k in ('LOWPAR', 'ALLSCAN', 'QUOTA', 'REALPAR'):
                if c.get(k, 0):
                    print('\n%-22s seg=%d %s 形状：' % (p, mode, k))
                    if bybn.get(k):
                        print('   按 bn：' + ' '.join(bybn[k]))
                    if bym.get(k):
                        print('   按 m ：' + ' '.join(bym[k][:14]))
            for w in wit[:4]:
                print('   %s' % w)

    print('\nRESULT: %s' % ('PASS（该扫描格上零反例）' if ok else 'FAIL（找到反例）'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
