# -*- coding: utf-8 -*-
"""census_c4row.py —— c4「行写回能否按连续查询号批量化」的**上限测量**（新建脚本）。

问题：任务书机制 = 「把连着的 Q 条查询的行攒进 UB，每 Q 条一次 DataCopyPad」。
      它成立的**必要条件**是：同一个核手里存在「全局查询号连续」的行。
      但 `RadiusGlobalCSR` 的分区是**格序排序位置** `[Q0i,Q1i)`（radius.cpp L4894-4898），
      写回按 `u.qif` 的**全局查询号 qi**（L5368）⇒ 每核的行集是 [0,m) 的一个**随机子集**。
本脚本在**旧路逐行写回**的循环里插三件事（不改任何既有文件；build_exe 用的是打过补丁的副本）：

  ① `rwrow`  = 行写回调用次数（= 旧路 DMA 次数；期望 = m）
  ② `rwadj`  = **到达序**相邻对（qi == 上一行 qi + 1）——流式攒批能合并的对数
  ③ `rwpair` = **按查询号排序后**相邻对（用每核 8 KB 位图判 `qi-1` 是否已在本核出现过）
             ⇒ 这是「UB 无限大 + 完美重排」时**最多能合并的行数**，即整个机制的**天花板**
  ④ 每核 `n / min / max / pair`：看行集的分散度（max-min 与 n 的比）

用法：python -X utf8 -B build/c4row/census_c4row.py [<包名>]      默认 v2474-t4tab
"""
import os
import re
import sys
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                'v2202_suite'))
import run_suite as RS      # noqa: E402

NBIT = 16384                # 每核位图覆盖 [0, NBIT) 的查询号

EXTRA_DECL = (
    'static long long g_rw_row = 0;    // 行写回次数（旧路 DMA 次数）\n'
    'static long long g_rw_adj = 0;    // 到达序相邻对\n'
    'static long long g_rw_pair = 0;   // 排序序相邻对（= 完美重排能省的行数）\n'
    'static long long g_rw_n[64];      // 每核行数\n'
    'static long long g_rw_min[64];    // 每核 min qi\n'
    'static long long g_rw_max[64];    // 每核 max qi\n'
    'static long long g_rw_pr[64];     // 每核 pair 数\n'
    'static long long g_rw_pv[64];     // 每核上一行 qi（-1 = 未设）\n'
    'static unsigned char g_rw_bm[64][%d];   // 每核位图\n'
    'static void RadiusRowCensus(long long qi, int b) {\n'
    '    if (b < 0 || b >= 64) { return; }\n'
    '    __atomic_fetch_add(&g_rw_row, 1, __ATOMIC_RELAXED);\n'
    '    ++g_rw_n[b];\n'
    '    if (g_rw_n[b] == 1 || qi < g_rw_min[b]) { g_rw_min[b] = qi; }\n'
    '    if (qi > g_rw_max[b]) { g_rw_max[b] = qi; }\n'
    '    if (g_rw_pv[b] >= 0 && qi == g_rw_pv[b] + 1) { ++g_rw_adj; }\n'
    '    g_rw_pv[b] = qi;\n'
    '    if (qi > 0 && qi < (long long)%d) {\n'
    '        const long long p = qi - 1;\n'
    '        if ((g_rw_bm[b][p >> 3] >> (int)(p & 7)) & 1) { ++g_rw_pair; ++g_rw_pr[b]; }\n'
    '    }\n'
    '    if (qi >= 0 && qi < (long long)%d) { g_rw_bm[b][qi >> 3] |= (unsigned char)(1u << (int)(qi & 7)); }\n'
    '}\n'
) % (NBIT // 8, NBIT, NBIT)

# 锚点：阶段 5 spOK 臂的逐行写回循环（`a.o1` 那支只在 !kW 直写时出现 ⇒ 两行合起来唯一）
A_ROW = ('                        if (kW && kScal) {\n'
         '                            RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)tq * kk8, kk);')
EXTRA_INJ = [
    (A_ROW, '                        RadiusRowCensus((long long)qi, (int)a.bid);\n' + A_ROW),
]

EXTRA_DUMP = (
    '    fprintf(stderr, "SORT rwrow=%lld rwadj=%lld rwpair=%lld\\n",\n'
    '        g_rw_row, g_rw_adj, g_rw_pair);\n'
    '    for (int b = 0; b < 64; ++b) {\n'
    '        if (g_rw_n[b] > 0) {\n'
    '            fprintf(stderr, "QSPAN b=%d n=%lld min=%lld max=%lld pair=%lld adj=0\\n",\n'
    '                b, g_rw_n[b], g_rw_min[b], g_rw_max[b], g_rw_pr[b]);\n'
    '        }\n'
    '    }\n'
)

PICK = ('csr-c4-d2k64-f32',)
# ① 判题口径实形（census2486 用的 c4 判题压测形）；② real_shape_bn40 的真形
EXTRA = [
    ('c4row-judge-n15350-m7585', 15350, 7585, 2, 32, 1.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4row-real-n24025-m7585', 24025, 7585, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
]
KEYS = ('csrok', 'spok', 'rwrow', 'rwadj', 'rwpair')


def patch():
    RS.DECL = RS.DECL + EXTRA_DECL
    RS.INJ = list(RS.INJ) + list(EXTRA_INJ)
    i = RS.DUMP.rindex('} } g_v2202_dump; }')
    RS.DUMP = RS.DUMP[:i] + EXTRA_DUMP + RS.DUMP[i:]


def spans(err):
    """把 DUMP 里的 QSPAN 行抓出来（parse_all 不认这种多字段行）。"""
    rows = []
    for mo in re.finditer(r'QSPAN b=(\d+) n=(\d+) min=(\d+) max=(\d+) pair=(\d+)', err or ''):
        rows.append(tuple(int(x) for x in mo.groups()))
    return rows


def main(argv):
    pkgs = argv[1:] or ['v2474-t4tab']
    patch()
    os.makedirs(RS.OUTD, exist_ok=True)
    for pkg in pkgs:
        exe, sec = RS.build_exe(pkg, '_rowcensus')
        print('=' * 118)
        print('[census_c4row] %s   编译 %.2f s' % (pkg, sec))
        print('%-26s b%-3s %-5s ' % ('case', 'n', 'res') + ' '.join('%-7s' % k for k in KEYS))
        for spec in list(RS.CASES) + EXTRA:
            name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
            if name not in PICK and spec not in EXTRA:
                continue
            case = RS.ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                                 seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                                 nohit=False, same=same, bx=bx, by=by, half=hf)
            c = case[1]
            for bn in bns:
                out = os.path.join(RS.OUTD, '%s_%s_b%d.txt' % (pkg, name, bn))
                raw, err = RS.ab.run(exe, c, out, bn)
                if raw is None:
                    print('%-26s b%-3d CRASH  %s' % (name, bn, (err or '')[-160:]))
                    continue
                ok, msg, det = RS.cmp_gold(raw, c)
                st = RS.parse_all(err)
                print('%-26s b%-3d %-5s ' % (name, bn, 'PASS' if ok else 'FAIL')
                      + ' '.join('%-7s' % st.get(k, '-') for k in KEYS))
                sp = spans(err)
                if sp:
                    tot = sum(r_[1] for r_ in sp)
                    pair = sum(r_[4] for r_ in sp)
                    print('    每核行集（%d 核，合计 n=%d，m=%d）：' % (len(sp), tot, m))
                    print('    %-5s %-6s %-7s %-7s %-7s %-6s %s'
                          % ('core', 'n', 'min', 'max', 'span', 'pair', 'span/n'))
                    for (b, nn, mn, mx, pr) in sp[:6]:
                        print('    %-5d %-6d %-7d %-7d %-7d %-6d %.1f'
                              % (b, nn, mn, mx, mx - mn, pr, (mx - mn) / float(nn)))
                    print('    … 只列前 6 核；Σpair=%d / Σn=%d = %.2f%% ⇒ '
                          '"完美重排 + 无限 UB" 也只能省 %d/%d 次行 DMA'
                          % (pair, tot, 100.0 * pair / max(tot, 1), pair, tot))
                print()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
