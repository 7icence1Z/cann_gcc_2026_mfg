# -*- coding: utf-8 -*-
"""census2486.py —— `v2486-c4qtile` 两条新臂的**执行计数**普查（新建脚本，不改既有脚本）。

为什么必须做（AGENTS.md §9-⑳ 门禁盲点 + `v1290-qtile8` 的先例）：
  `run_suite.py` 的 `b1` 用例 `csr=0`（进场即 `return`），本包新增的两条臂（QWIN 窗口装载、
  XYPK 交错池装填）在那些用例里**一次都不跑**。本脚本用与 `build/kthhit_census.py` **同一套
  INJ 文本注入机制**往两个新分支里插原子计数，再按判题实形（`n=15350 / m=7585 / bn=40`）跑一遍，
  给出「每核窗口装载次数 / 每核格子数 / xyPk 装填次数」的**实测值**（不是推算值）。

用法：python -X utf8 -B build/c4qtile/census2486.py [<包名> ...]   默认 v2486-c4qtile
"""
import os
import sys
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                'v2202_suite'))
import run_suite as RS      # noqa: E402

EXTRA_DECL = (
    'static long long g_qt_ld = 0;     // QWIN 窗口装载次数（每次 = 3 次 DMA）\n'
    'static long long g_qt_hit = 0;    // spOK 主循环 qp 迭代次数（= 旧路的装载次数）\n'
    'static long long g_qt_stale = 0;  // 兜底臂作废窗口次数（QWIN 失效点）\n'
    'static long long g_qt_cell = 0;   // 进主臂的格数（每核口径用 40 核除）\n'
    'static long long g_qt_xy = 0;     // XYPK 交错池装填次数（= 被打到的格数）\n'
    'static long long g_qt_gth = 0;    // XYPK 的 Gather 次数（解交错 op 计数）\n'
)

# 三个锚点都必须在本包 `op_kernel/radius.cpp` 里唯一
A_LD = '                if (qWinS != wS || qWinN != wN) {'
A_HIT = '                const int32_t qo = qbase - qWinS;'
A_XY = '                const int32_t CH = RadiusCsrUB<DD>::rampL;   // 坡道长度 = 单块最大解交错 lane 数'
A_CELL = '    for (int32_t c = cB; c < cE; ++c) {'
A_GTH = 'Gather(u.ppy[(uint32_t)(wr + t0)], u.ppz, rE, 4u, (uint32_t)ch);'

EXTRA_INJ = [
    (A_LD, A_LD + '\n                    __atomic_fetch_add(&g_qt_ld, 1, __ATOMIC_RELAXED);'),
    (A_HIT, '                __atomic_fetch_add(&g_qt_hit, 1, __ATOMIC_RELAXED);\n' + A_HIT),
    (A_XY, A_XY + '\n                __atomic_fetch_add(&g_qt_xy, 1, __ATOMIC_RELAXED);'),
    (A_CELL, A_CELL + '\n        __atomic_fetch_add(&g_qt_cell, 1, __ATOMIC_RELAXED);'),
    (A_GTH, '                        __atomic_fetch_add(&g_qt_gth, 1, __ATOMIC_RELAXED);\n' + A_GTH),
]

EXTRA_DUMP = (
    '    fprintf(stderr, "SORT qtld=%lld qthit=%lld qtcell=%lld qtxy=%lld qtgth=%lld\\n",\n'
    '        g_qt_ld, g_qt_hit, g_qt_cell, g_qt_xy, g_qt_gth);\n'
)

PICK = ('csr-c4-d2k64-f32',)
# 判题实形：d=2 / k=32 / fp32 / r=1.0 / ign=False / bn=40（`build/c4ops/C4_CSR_CENSUS.md`）
EXTRA = [
    ('c4judge-n15350-m7585', 15350, 7585, 2, 32, 1.0, 'f32', 0, False, 400, 1, 1, (40,)),
]
KEYS = ('csrok', 'spok', 'poolg', 'qtcell', 'qthit', 'qtld', 'qtxy', 'qtgth')


def patch():
    RS.DECL = RS.DECL + EXTRA_DECL
    RS.INJ = list(RS.INJ) + list(EXTRA_INJ)
    i = RS.DUMP.rindex('} } g_v2202_dump; }')
    RS.DUMP = RS.DUMP[:i] + EXTRA_DUMP + RS.DUMP[i:]


def main(argv):
    pkgs = argv[1:] or ['v2486-c4qtile']
    patch()
    os.makedirs(RS.OUTD, exist_ok=True)
    for pkg in pkgs:
        exe, sec = RS.build_exe(pkg, '_qtcensus')
        print('=' * 118)
        print('[census2486] %s   编译 %.2f s' % (pkg, sec))
        print('%-24s b%-3s %-5s ' % ('case', 'n', 'res') + ' '.join('%-7s' % k for k in KEYS))
        for spec in list(RS.CASES) + EXTRA:
            name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
            if name not in PICK and spec not in EXTRA:
                continue
            case = RS.ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                                 seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                                 nohit=(name == 'nohit-d2k8-f32'), same=same,
                                 bx=bx, by=by, half=hf)
            c = case[1]
            for bn in bns:
                out = os.path.join(RS.OUTD, '%s_%s_b%d.txt' % (pkg, name, bn))
                raw, err = RS.ab.run(exe, c, out, bn)
                if raw is None:
                    print('%-24s b%-3d CRASH  %s' % (name, bn, (err or '')[-160:]))
                    continue
                ok, msg, det = RS.cmp_gold(raw, c)
                st = RS.parse_all(err)
                print('%-24s b%-3d %-5s ' % (name, bn, 'PASS' if ok else 'FAIL')
                      + ' '.join('%-7s' % st.get(k, '-') for k in KEYS))
        print()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
