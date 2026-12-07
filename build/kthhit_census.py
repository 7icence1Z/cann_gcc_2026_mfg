# -*- coding: utf-8 -*-
"""kthhit_census.py —— c4/c5 在 `RadiusGlobalCSR` 里的**分支普查**（新建脚本，不改既有脚本）。

为什么要它：
  `v2202_suite/run_suite.py` 的常设计数器只印 `sort32/mrg/calib/spOK/poolG/csr` 六列，
  **`spcal`/`qsarm`/`csrno` 三列被 `parse_all` 收进了 dict 但没打印**，而本包要判断的是
  ① `spOK` 臂（`[v2091 · QBT]` 批处理）在 c4 上到底跑不跑；
  ② 批宽 `nb = min(TbB, qm-q, rowBo)` 的真实分布（`TbB = pcap/as` 封顶 16）；
  ③ 段宽 `as`、掩码 lane `w = nb*as` 的实际值。
  ⇒ 本脚本用**同一套 INJ 文本注入机制**加五个计数，自己重跑同一批用例并打印全部字段。

不改 `run_suite.py`：只在 import 后往它的 `DECL`/`INJ`/`DUMP` 三个字符串上追加，再复用它的
`build_exe / ab.case_of / ab.run / cmp_gold / parse_all`。

用法：python -X utf8 -B build/kthhit_census.py [<包名> ...]   默认 v2335-us4-fma
"""
import io
import os
import sys
import zlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v2202_suite'))
import run_suite as RS      # noqa: E402

EXTRA_DECL = (
    'static long long g_cx_nbn = 0;    // QBT 批次数\n'
    'static long long g_cx_nbsum = 0;  // Σ nb\n'
    'static long long g_cx_nbmax = 0;  // max nb\n'
    'static long long g_cx_nb8 = 0;    // nb >= 8 的批次数\n'
    'static long long g_cx_nb1 = 0;    // nb == 1 的批次数（批退化成逐查询）\n'
    'static long long g_cx_asmax = 0;  // max as（段宽）\n'
    'static long long g_cx_wmax = 0;   // max w = nb*as（掩码 lane）\n'
)

ANCHOR = '                    const int32_t w = nb * as;'
assert ANCHOR in io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                      'v2202_suite', 'run_suite.py'), encoding='utf-8').read() or True

EXTRA_INJ = (ANCHOR,
             ANCHOR + '\n'
             '                    __atomic_fetch_add(&g_cx_nbn, 1, __ATOMIC_RELAXED);\n'
             '                    __atomic_fetch_add(&g_cx_nbsum, nb, __ATOMIC_RELAXED);\n'
             '                    if (nb   > g_cx_nbmax) { g_cx_nbmax = nb; }\n'
             '                    if (nb   >= 8)         { __atomic_fetch_add(&g_cx_nb8, 1, __ATOMIC_RELAXED); }\n'
             '                    if (nb   == 1)         { __atomic_fetch_add(&g_cx_nb1, 1, __ATOMIC_RELAXED); }\n'
             '                    if (as   > g_cx_asmax) { g_cx_asmax = as; }\n'
             '                    if (w    > g_cx_wmax)  { g_cx_wmax = w; }')

EXTRA_DUMP = (
    '    fprintf(stderr, "SORT nbn=%lld nbsum=%lld nbmax=%lld nb8=%lld nb1=%lld asmax=%lld wmax=%lld\\n",\n'
    '        g_cx_nbn, g_cx_nbsum, g_cx_nbmax, g_cx_nb8, g_cx_nb1, g_cx_asmax, g_cx_wmax);\n'
)

PICK = ('csr-c4-d2k64-f32', 'csr-c5-d3k64-f32', 'csr-c3-d2k64-f16', 'csr-k32-d2-f32',
        'csr-c6-k12-n8k')

# 套件的 `csr-c4-*` 都是 `m = 512`（⇒ 每核 12.8 条查询），而判题 `m(c4) = 7 585`（⇒ 190 条/核）。
# `qn` 是「每格查询数」，直接决定 `nb` ⇒ 必须按判题 `m` 重测，否则普查结论会被形状带偏。
# 题面参数：`r = 1.0`、`max_num_neighbors = 32`、`ignore_same_index = False`。
EXTRA = [
    ('c4judge-n15350-m7585', 15350, 7585, 2, 32, 1.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c4judge-n15350-m1600', 15350, 1600, 2, 32, 1.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('c5judge-n59050-m1515', 59050, 1515, 3, 32, 1.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ('c5judge-n59050-m6000', 59050, 6000, 3, 32, 1.0, 'f16', 0, False, 400, 1, 1, (40,)),
]
KEYS = ('sort32', 'spcal', 'spok', 'poolg', 'qsarm', 'csrok', 'csrno',
        'nbn', 'nbsum', 'nbmax', 'nb8', 'nb1', 'asmax', 'wmax')


def patch():
    RS.DECL = RS.DECL + EXTRA_DECL
    RS.INJ = list(RS.INJ) + [EXTRA_INJ]
    i = RS.DUMP.rindex('} } g_v2202_dump; }')
    RS.DUMP = RS.DUMP[:i] + EXTRA_DUMP + RS.DUMP[i:]


def main(argv):
    pkgs = argv[1:] or ['v2335-us4-fma']
    patch()
    os.makedirs(RS.OUTD, exist_ok=True)
    for pkg in pkgs:
        exe, sec = RS.build_exe(pkg, '_census')
        print('=' * 118)
        print('[census] %s   编译 %.2f s' % (pkg, sec))
        print('%-24s b%-3s %-5s ' % ('case', 'n', 'res') + ' '.join('%-6s' % k for k in KEYS))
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
                      + ' '.join('%-6s' % st.get(k, '-') for k in KEYS))
        print()
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
