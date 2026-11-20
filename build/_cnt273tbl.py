# -*- coding: utf-8 -*-
"""真实入口占据表：M=40,K=4 与 M=41,K=5，bn 从 1 到 64，8 个基址相位。

只回答一个问题：**行归属划分下，多少核真的在干活、每核扫多少条查询**。
（上一轮 `_cnt273b.py` 报的 LOWPAR/ALLSCAN/QUOTA 里混了判据错误，这里用原始量取代它们：
 `lines` = 张量触到的绝对 64 B 行数、`active` = 真正写过槽的核数、`maxscan`/`totalscan` = 扫描条数。）
"""
import importlib.util
import os
import subprocess
import sys

BUILD = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BUILD)

TBL_MAIN = r'''
// ===================== 真实入口占据表 =====================
int main(int argc, char **argv) {
    const int mode = (argc > 1) ? atoi(argv[1]) : 0;
    g_D = 3; g_N = 200;
    g_BX = (mode == 1) ? 3 : 1;
    g_BY = g_BX;
    static const int64_t MS[] = {40, 41};
    static const int64_t KS[] = {4, 5};
    static const int64_t BNS[] = {1, 2, 4, 8, 16, 20, 24, 32, 40, 41, 44, 48, 52, 56, 64};
    const int NB = (int)(sizeof(BNS) / sizeof(BNS[0]));
    std::vector<int> wcnt((size_t)MAXSLOT, 0), winn((size_t)MAXSLOT, -1);
    std::vector<int> lw((size_t)(MAXSLOT / 8 + 8), -1);
    std::vector<int64_t> ref((size_t)MAXSLOT, 0);
    g_arena.assign((size_t)(MAXSLOT + 32), 0);
    for (int e = 0; e < 2; ++e) {
        g_M = MS[e]; g_K = KS[e]; g_E = g_M * g_K;
        make_data(7); mk_tiling();
        printf("ENTRY m=%lld k=%lld E=%lld D=%lld\n", (long long)g_M, (long long)g_K,
               (long long)g_E, (long long)(2 * g_E));
        for (int si = 0; si < 8; ++si) {
            const int64_t off = si * 8;
            set_shift(off);
            const int64_t baseline = (int64_t)(((uintptr_t)g_out) >> 6);
            fill_sent(); g_scan = 0; run_core(1, 0);
            for (int64_t i = 0; i < 2 * g_E; ++i) { ref[(size_t)i] = g_out[i]; }
            // 张量触到的行数（由单核写出的槽集决定）
            std::fill(lw.begin(), lw.end(), 0);
            int64_t lines = 0;
            for (int64_t i = 0; i < 2 * g_E; ++i) {
                const int64_t ln = (int64_t)(((uintptr_t)(g_out + i)) >> 6) - baseline;
                if (ln >= 0 && ln < (int64_t)lw.size() && lw[(size_t)ln] == 0) { lw[(size_t)ln] = 1; ++lines; }
            }
            for (int ib = 0; ib < NB; ++ib) {
                const int64_t BN = BNS[ib];
                std::fill(wcnt.begin(), wcnt.end(), 0);
                std::fill(winn.begin(), winn.end(), -1);
                int64_t active = 0, maxscan = 0, totalscan = 0, oob = 0;
                for (int64_t bid = 0; bid < BN; ++bid) {
                    fill_sent(); g_scan = 0; run_core(BN, bid);
                    totalscan += g_scan;
                    if (g_scan > maxscan) { maxscan = g_scan; }
                    for (int64_t i = 2 * g_E; i < 2 * g_E + 8; ++i) { if (g_out[i] != CANARY) { ++oob; } }
                    bool any = false;
                    for (int64_t i = 0; i < 2 * g_E; ++i) {
                        if (g_out[i] != SENT) {
                            ++wcnt[(size_t)i];
                            if (wcnt[(size_t)i] == 1) { winn[(size_t)i] = (int)bid; }
                            any = true;
                        }
                    }
                    if (any) { ++active; }
                }
                int64_t missing = 0, multi = 0, shared = 0;
                std::fill(lw.begin(), lw.end(), -1);
                for (int64_t i = 0; i < 2 * g_E; ++i) {
                    if (wcnt[(size_t)i] == 0) { ++missing; }
                    if (wcnt[(size_t)i] > 1) { ++multi; }
                    if (winn[(size_t)i] < 0) { continue; }
                    const int64_t ln = (int64_t)(((uintptr_t)(g_out + i)) >> 6) - baseline;
                    if (ln < 0 || ln >= (int64_t)lw.size()) { continue; }
                    int &w = lw[(size_t)ln];
                    if (w == -1) { w = winn[(size_t)i]; }
                    else if (w != -2 && w != winn[(size_t)i]) { w = -2; }
                }
                int64_t sharedlines = 0;
                for (size_t ln = 0; ln < lw.size(); ++ln) { if (lw[ln] == -2) { ++sharedlines; } }
                printf("TBL m=%lld k=%lld bn=%lld off=%lld lines=%lld active=%lld maxscan=%lld totalscan=%lld 2m=%lld miss=%lld multi=%lld shared=%lld oob=%lld\n",
                       (long long)g_M, (long long)g_K, (long long)BN, (long long)off,
                       (long long)lines, (long long)active, (long long)maxscan,
                       (long long)totalscan, (long long)(2 * g_M), (long long)missing,
                       (long long)multi, (long long)sharedlines, (long long)oob);
            }
        }
    }
    return 0;
}
'''


def build(pkg, exe, accb):
    body, _ = accb.extract(pkg)
    body = accb.instrument(body, pkg)
    prefix = accb.HARNESS_MAIN[:accb.HARNESS_MAIN.index('int main(')]
    cpp = os.path.join(BUILD, '_cnt273tbl_%s.cpp' % pkg)
    with open(cpp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(accb.HARNESS_HEAD)
        f.write(body)
        f.write('\n')
        f.write(prefix)
        f.write(TBL_MAIN)
    inc = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel')
    r = subprocess.run(['g++', '-O2', '-std=c++17', '-I', inc, cpp, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr[:6000])
        raise SystemExit('编译失败：%s' % pkg)


def parse(out):
    rows = []
    for ln in out.strip().split('\n'):
        if ln.startswith('TBL '):
            d = {}
            for tok in ln.split()[1:]:
                a, _, v = tok.partition('=')
                d[a] = int(v)
            rows.append(d)
    return rows


def main():
    spec = importlib.util.spec_from_file_location('accb', os.path.join(BUILD, '_acc_v273b.py'))
    accb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(accb)
    pkgs = ['v202-faithful', 'v273-v202-lineowner']
    data = {}
    for p in pkgs:
        exe = os.path.join(BUILD, '_cnt273tbl_%s.exe' % p)
        build(p, exe, accb)
        r = subprocess.run([exe, '0'], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode != 0:
            raise SystemExit('运行失败 %s: %s' % (p, r.stderr[:1000]))
        data[p] = parse(r.stdout)

    # 每个 (m,k,bn) 的 8 个相位里，取最差的一相看占用
    key = lambda d: (d['m'], d['k'], d['bn'])
    agg = {}
    for p in pkgs:
        for d in data[p]:
            kk = (p,) + key(d)
            a = agg.setdefault(kk, {'lines': set(), 'active': [], 'maxscan': [], 'totalscan': [],
                                    'miss': 0, 'multi': 0, 'shared': 0, 'oob': 0})
            a['lines'].add(d['lines'])
            a['active'].append(d['active'])
            a['maxscan'].append(d['maxscan'])
            a['totalscan'].append(d['totalscan'])
            a['miss'] += d['miss']
            a['multi'] += d['multi']
            a['shared'] += d['shared']
            a['oob'] += d['oob']

    for (m, k) in ((40, 4), (41, 5)):
        print('\n=== m=%d k=%d ===' % (m, k))
        print('%-4s | %-22s | %-26s' % ('bn', 'v202 行/活动核/最大扫', 'v273 行/活动核/最大扫'))
        print('-' * 74)
        for bn in (1, 2, 4, 8, 16, 20, 24, 32, 40, 41, 44, 48, 52, 56, 64):
            cells = []
            for p in pkgs:
                a = agg[(p, m, k, bn)]
                rr = '/'.join(sorted(str(x) for x in a['lines']))
                cells.append('行%s 核%2d–%2d 扫%2d–%2d' % (
                    rr, min(a['active']), max(a['active']), min(a['maxscan']), max(a['maxscan'])))
            print('%-4d | %-22s | %-26s' % (bn, cells[0], cells[1]))

    print('\n正确性（全部 2×15×8 个格点求和）：')
    for p in pkgs:
        miss = sum(d['miss'] for d in data[p])
        multi = sum(d['multi'] for d in data[p])
        shared = sum(d['shared'] for d in data[p])
        oob = sum(d['oob'] for d in data[p])
        print('  %-22s 漏槽 %d  重复写 %d  共享行 %d  越界 %d  （格点 %d）'
              % (p, miss, multi, shared, oob, len(data[p])))

    print('\n占用缺口（active < min(bn, lines)，只列非平凡格）：')
    for p in pkgs:
        for (pp, m, k, bn), a in sorted(agg.items()):
            if pp != p:
                continue
            lines = min(a['lines'])
            need = min(bn, lines)
            worst = min(a['active'])
            if lines > 1 and worst < need:
                print('  %-22s m=%d k=%d bn=%2d 行%2d 需%2d 实测%2d（扫 %d/%d 条）'
                      % (p, m, k, bn, lines, need, worst, min(a['maxscan']), 2 * m))
    return 0


if __name__ == '__main__':
    sys.exit(main())
