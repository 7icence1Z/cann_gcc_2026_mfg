# -*- coding: utf-8 -*-
"""给 `_cnt273.py` 的扫描器补两条反例判据（就地改写生成出来的 C++ 源码太脆，直接改脚本）。

新增：
  I8 并行度下界 —— 有 L>1 条绝对行、bn>1 时，活动核数必须 >= min(bn, L)
     （否则"把活全压给一个核"这种退化实现也能满足 I1–I5，扫描就白跑了）
  I9 份额上限   —— m>8 时任何一核都不许扫满全部 m 条查询（份额 = ceil(m/bn) + 4）

只改 `_cnt273.py` 里的 SWEEP_MAIN 与汇总打印，其余复用。
"""
import io
import os
import re

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_cnt273.py')
src = open(P, encoding='utf-8').read()

# 1) 反例种类表：8 → 10
old_kn = '''static const char *KN[8] = {"MISSING", "MULTI", "SHARED", "OOB", "DIFF", "REFMISS", "REFOFF", "X"};'''
new_kn = '''static const char *KN[10] = {"MISSING", "MULTI", "SHARED", "OOB", "DIFF", "REFMISS", "REFOFF",
                             "LOWPAR", "ALLSCAN", "X"};'''
assert src.count(old_kn) == 1
src = src.replace(old_kn, new_kn)

# 2) 计数器维度 8 → 10
src = src.replace('static int64_t g_cnt[8];\nstatic int64_t g_pr[8];',
                  'static int64_t g_cnt[10];\nstatic int64_t g_pr[10];')
src = src.replace('for (int t = 0; t < 8; ++t) { g_cnt[t] = 0; g_pr[t] = 0; }',
                  'for (int t = 0; t < 10; ++t) { g_cnt[t] = 0; g_pr[t] = 0; }')
src = src.replace('for (int t = 0; t < 8; ++t) { printf("COUNT %-8s %lld\\n", KN[t], (long long)g_cnt[t]); }',
                  'for (int t = 0; t < 10; ++t) { printf("COUNT %-8s %lld\\n", KN[t], (long long)g_cnt[t]); }')

# 3) 核循环里记录活动核与扫描量
old_loop = '''                    int64_t oob = 0;
                    for (int64_t bid = 0; bid < BN; ++bid) {
                        fill_sent(); g_scan = 0; run_core(BN, bid);
                        for (int64_t i = 2 * g_E; i < 2 * g_E + 8; ++i) {
                            if (g_out[i] != CANARY) { ++oob; }
                        }
                        for (int64_t i = 0; i < 2 * g_E; ++i) {
                            if (g_out[i] != SENT) {
                                ++swcnt[(size_t)i];
                                if (swcnt[(size_t)i] == 1) {
                                    swinner[(size_t)i] = (int)bid;
                                    swval[(size_t)i] = g_out[i];
                                }
                            }
                        }
                    }'''
new_loop = '''                    int64_t oob = 0, active = 0, maxscan = 0;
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
                    }'''
assert src.count(old_loop) == 1
src = src.replace(old_loop, new_loop)

# 4) 统计触到的绝对行数 + 两条新断言
old_chk = '''                    if (oob)     { rep(3, g_M, g_K, BN, off, oob); }'''
new_chk = '''                    int64_t lines_touched = 0;
                    for (size_t ln = 0; ln < slinew.size(); ++ln) {
                        if (slinew[ln] != -1) { ++lines_touched; }
                    }
                    if (BN > 1 && lines_touched > 1) {
                        const int64_t need = (BN < lines_touched) ? BN : lines_touched;
                        if (active < need) { rep(7, g_M, g_K, BN, off, active); }
                    }
                    if (g_M > 8 && maxscan >= g_M) { rep(8, g_M, g_K, BN, off, maxscan); }
                    if (oob)     { rep(3, g_M, g_K, BN, off, oob); }'''
assert src.count(old_chk) == 1
src = src.replace(old_chk, new_chk)

# 5) 驱动侧：两种判据一起断言
src = src.replace(
    "    KINDS = ['MISSING', 'MULTI', 'SHARED', 'OOB', 'DIFF', 'REFMISS', 'REFOFF']",
    "    KINDS = ['MISSING', 'MULTI', 'SHARED', 'OOB', 'DIFF', 'REFMISS', 'REFOFF',\n             'LOWPAR', 'ALLSCAN']")
src = src.replace(
    """    print('\\n%-22s %3s %8s %8s %8s %7s %6s %8s %8s' %
          ('包', 'seg', 'points', '漏槽', '重复写', '共享行', '越界', '不一致', '单核漂移'))
    print('-' * 92)""",
    """    print('\\n%-22s %3s %8s %8s %8s %7s %6s %8s %8s %7s %7s' %
          ('包', 'seg', 'points', '漏槽', '重复写', '共享行', '越界', '不一致', '单核漂移', '并行不足', '一核扫全'))
    print('-' * 108)""")
src = src.replace(
    """            print('%-22s %3d %8s %8d %8d %8d %7d %8d %8d' % (
                p, mode, grid.get('points', '?'), c['MISSING'], c['MULTI'], c['SHARED'],
                c['OOB'], c['DIFF'], c['REFOFF']))""",
    """            print('%-22s %3d %8s %8d %8d %8d %7d %8d %8d %7d %7d' % (
                p, mode, grid.get('points', '?'), c['MISSING'], c['MULTI'], c['SHARED'],
                c['OOB'], c['DIFF'], c['REFOFF'], c['LOWPAR'], c['ALLSCAN']))""")

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(src)
print('已改写 %s：%d B' % (os.path.basename(P), len(src.encode('utf-8'))))
