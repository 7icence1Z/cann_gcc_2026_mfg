# -*- coding: utf-8 -*-
"""每核写了哪些槽：直接量出切点结构（不做静态推断）。

对给定 (m,k,bn,off) 逐核跑，只灌哨兵不共享，输出
  CORE bid slots=<写了几槽> q0=<最小槽号对应查询> q1=<最大槽号对应查询> lo=<最小槽号> hi=<最大槽号>
由此可读出：每核的槽区间是否对齐 64 B、轮到第几个核开始空转。
"""
import importlib.util
import os
import subprocess
import sys

BUILD = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BUILD)

DIAG_MAIN = r'''
int main(int argc, char **argv) {
    g_D = 3; g_N = 200; g_BX = 1; g_BY = 1;
    g_M = atoll(argv[1]); g_K = atoll(argv[2]);
    const int64_t BN = atoll(argv[3]); const int64_t OFF = atoll(argv[4]);
    g_E = g_M * g_K;
    make_data(7); mk_tiling();
    g_arena.assign((size_t)(MAXSLOT + 32), 0);
    set_shift(OFF);
    const int64_t baseline = (int64_t)(((uintptr_t)g_out) >> 6);
    printf("HEAD m=%lld k=%lld bn=%lld off=%lld E=%lld D=%lld\n",
           (long long)g_M, (long long)g_K, (long long)BN, (long long)OFF,
           (long long)g_E, (long long)(2 * g_E));
    int64_t total = 0, active = 0;
    for (int64_t bid = 0; bid < BN; ++bid) {
        fill_sent(); g_scan = 0; run_core(BN, bid);
        int64_t n = 0, lo = -1, hi = -1, lof = -1, hif = -1;
        for (int64_t i = 0; i < 2 * g_E; ++i) {
            if (g_out[i] != SENT) {
                ++n;
                if (lo < 0) { lo = i; }
                hi = i;
                if (i < g_E) { if (lof < 0) { lof = i; } hif = i; }
            }
        }
        total += n;
        if (n) { ++active; }
        // 槽区间换算成"行内起止"和"查询号"，便于与切点公式对照
        printf("CORE %lld n=%lld lo=%lld hi=%lld scan=%lld row0=[%lld,%lld]\n",
               (long long)bid, (long long)n, (long long)lo, (long long)hi,
               (long long)g_scan, (long long)lof, (long long)hif);
    }
    printf("SUM active=%lld slots=%lld need=%lld\n", (long long)active,
           (long long)total, (long long)(2 * g_E));
    return 0;
}
'''


def build(pkg, exe, accb):
    body, _ = accb.extract(pkg)
    body = accb.instrument(body, pkg)
    prefix = accb.HARNESS_MAIN[:accb.HARNESS_MAIN.index('int main(')]
    cpp = os.path.join(BUILD, '_cnt273diag_%s.cpp' % pkg)
    with open(cpp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(accb.HARNESS_HEAD)
        f.write(body)
        f.write('\n')
        f.write(prefix)
        f.write(DIAG_MAIN)
    inc = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel')
    r = subprocess.run(['g++', '-O2', '-std=c++17', '-I', inc, cpp, '-o', exe],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        print(r.stderr[:5000])
        raise SystemExit('编译失败 %s' % pkg)


def main():
    spec = importlib.util.spec_from_file_location('accb', os.path.join(BUILD, '_acc_v273b.py'))
    accb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(accb)
    pkg = 'v273-v202-lineowner'
    exe = os.path.join(BUILD, '_cnt273diag_%s.exe' % pkg)
    build(pkg, exe, accb)
    for (m, k, bn, off) in ((40, 4, 40, 0), (40, 4, 40, 40), (41, 5, 41, 0), (41, 5, 40, 0)):
        r = subprocess.run([exe, str(m), str(k), str(bn), str(off)],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode != 0:
            raise SystemExit('运行失败 %s' % r.stderr[:800])
        lines = [l for l in r.stdout.strip().split('\n')]
        print('\n' + lines[0])
        ch = []
        for l in lines[1:]:
            if l.startswith('SUM'):
                print(l)
                continue
            d = {}
            for tok in l.split()[2:]:
                a, _, v = tok.partition('=')
                if a == 'row0':
                    d['row0'] = [int(x) for x in v.strip('[]').split(',')]
                else:
                    d[a] = int(v)
            ch.append(d)
        # 只打非空核 + 前若干空核，避免刷屏
        act = [d for d in ch if d['n'] > 0]
        print('非空核 %d 个；逐核槽数：' % len(act))
        print('  ' + ' '.join('%d:%d' % (d['CORE'] if 'CORE' in d else i, d['n'])
                              for i, d in enumerate(ch)))
        print('逐核 row0 槽区间（空核记 -）：')
        print('  ' + ' '.join('[%d,%d]' % (d['row0'][0], d['row0'][1]) if d['n'] and d['row0'][0] >= 0
                              else '-' for i, d in enumerate(ch)))
        print('逐核扫描条数：')
        print('  ' + ' '.join(str(d['scan']) for d in ch))
    return 0


if __name__ == '__main__':
    sys.exit(main())
