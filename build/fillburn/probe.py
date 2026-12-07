# -*- coding: utf-8 -*-
"""burn 执行计数探针（AGENTS §9 ⑳ 要求的"插桩执行计数"）。

做法：把 v1619-fillburn 的 kernel **逐字复制**一份到 build/fillburn/tmp/，在每个
`RadiusFillBurn(...)` 调用点**同一行前面**插入 `FB_S(i, <该点的 bfull 表达式>);`
（6 个点按文件顺序编号 0..5），再配一份把 `FILLBURN` 行打到 stderr 的 drv 拷贝。
内核语义与计时尺本身一字不改 ⇒ 计数就是"尺子真的被烧了几档"。

点号（= NOTES §3 的 burn 站点表顺序）：
  0 = 逐查询标量臂 RadiusScanQuery   @ radius_done:
  1 = 倒扫臂 RadiusScanBlock         @ block_tail:
  2 = 门控臂 fp32 RadiusVecGateScan  @ bq 批末
  3 = 门控臂 fp16 RadiusVecGateScanHalf @ bq 批末
  4 = 网格臂 RadiusGridScan          @ chunk 末
  5 = cells 臂 RadiusCellGroup       @ RadiusCellExact 之后

用法: python -X utf8 -B build/fillburn/probe.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, 'tmp')
os.makedirs(OUTD, exist_ok=True)
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1619-fillburn', 'op_kernel', 'radius.cpp')
assert os.path.isfile(PKG), PKG

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())
_ARGS = [a for a in sys.argv[1:] if not a.startswith('-')]
ONLY = _ARGS[0] if _ARGS else None

SITES = [
    ('scalar',  '(void)RadiusFillBurn(((k > 0) && (cnt >= k)) ? 1 : 0, o0, k);',
                '(((k > 0) && (cnt >= k)) ? 1 : 0)'),
    ('blocked', '(void)RadiusFillBurn(nfull, a.o0, a.k);', 'nfull'),
    ('gate32',  'uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);', 'nfull'),
    ('gate16',  'uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);', 'nfull'),
    ('grid',    'uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);', 'nfull'),
    ('cells',   'uint64_t zz = RadiusFillBurn((int64_t)nf, a.o0, a.k);', 'nf'),
    # 站点 6 不是 burn 点，是"进 cells 分组的查询条数"分母探针：用来解释 Σbfull 与 m 的比值
    ('cells-visits', '''    float lo[3]={}, hi[3]={};
    for (int q=0; q<nq; ++q) {''', 'nq'),
]

PRE = '''static long long g_fill_bfull[8] = {0,0,0,0,0,0,0,0};
static long long g_fill_calls[8] = {0,0,0,0,0,0,0,0};
#define FB_S(i, n) do { const long long fb_n_ = (long long)(n); \\
    if (fb_n_ > 0) { g_fill_bfull[i] += fb_n_; ++g_fill_calls[i]; } } while (0)
'''

SUITE = [
    ('n256-d2-k8',         256,   33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n257-d3-k32',        257,   97,  3, 32, 6.0,  'f32', False, False, 400),
    ('n1025-d2-k8',        1025,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-k8',        1025,  33,  3, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-f16-k32',   1025,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('n2048-d2-k8',        2048,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n2049-d2-k16',       2049,  33,  2, 16, 6.0,  'f32', False, False, 400),
    ('n4097-d2-k8',        4097,  40,  2, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d3-k8',        4097,  40,  3, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d2-f16-k8',    4097,  40,  2, 8,  6.0,  'f16', False, False, 400),
    ('n4097-d3-k64',       4097,  40,  3, 64, 6.0,  'f32', False, False, 400),
    ('n16385-d2-k32',      16385, 33,  2, 32, 6.0,  'f32', False, False, 400),
    ('dense-d2-n4097',     4097,  33,  2, 8,  2.0,  'f32', False, False, 4),
    ('dense-d3-n1025',     1025,  97,  3, 8,  2.0,  'f32', False, False, 4),
    ('dense-f16-d2-n4097', 4097,  33,  2, 8,  2.0,  'f16', False, False, 4),
    ('fullk8-d2-n4097',    4097,  4097, 2, 8, 100.0, 'f32', False, True,  4),
    ('fullk64-d3-n1025',   1025,  1025, 3, 64, 100.0, 'f32', False, True,  4),
    ('r0-d2-n4097',        4097,  40,  2, 8,  0.0,  'f32', False, False, 400),
    ('r0-d3-n1025',        1025,  97,  3, 8,  0.0,  'f32', False, False, 400),
    ('ign-d2-n1025',       1025,  1025, 2, 16, 6.0, 'f32', True,  True,  400),
    ('ign-d3-n1025-f16',   1025,  1025, 3, 8,  6.0, 'f16', True,  True,  400),
    ('f16-d3-n4097-k32',   4097,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('f16-d2-n2049-k4',    2049,  33,  2, 4,  6.0,  'f16', False, False, 400),
    ('sparse-k64-d2-n2049',  2049, 33, 2, 64, 6.0,  'f32', False, False, 400),
    ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 'f32', False, False, 400),
    ('m75-k64-d2-n256',    256,  75,  2, 64, 6.0,  'f32', False, False, 400),
    ('m75-k128-d2-n256',   256,  75,  2, 128, 6.0, 'f32', False, False, 400),
    ('packmix-d2-n4097',   4097, 33,  2, 16, 6.0, 'f32', False, False, 200),
    ('packofl-d2-n4097',   4097, 33,  2, 16, 6.0, 'f32', False, False, 100),
]
PC = [
    ('cells-c4like-k64',    20000,  6000,  2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000, 6000,  2, 64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',     16384,  6144,  2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',   24576,  6144,  2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32', 20000,  6000,  3, 32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440, 5100,  3, 64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2', 61440,  5100,  2, 32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',       20000, 20000,  2, 16,  6.0, 'f32', True,  True,  400),
]


def build_twin(core_src):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    old = '    return (g_fail == 0) ? 0 : 1;'
    assert drv.count(old) == 1
    pr = ('    fprintf(stderr, "FILLBURN m=%lld k=%lld q=%lld,%lld,%lld,%lld,%lld,%lld,%lld"\n'
          '            " c=%lld,%lld,%lld,%lld,%lld,%lld,%lld\\n",\n'
          '            (long long)c.M, (long long)c.K,\n'
          '            g_fill_bfull[0], g_fill_bfull[1], g_fill_bfull[2],\n'
          '            g_fill_bfull[3], g_fill_bfull[4], g_fill_bfull[5], g_fill_bfull[6],\n'
          '            g_fill_calls[0], g_fill_calls[1], g_fill_calls[2],\n'
          '            g_fill_calls[3], g_fill_calls[4], g_fill_calls[5], g_fill_calls[6]);\n')
    drv = drv.replace(old, pr + old)
    parts = [
        '// 自动生成，勿手改（build/fillburn/probe.py）',
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        PRE, core_src, drv,
    ]
    tu = os.path.join(OUTD, '_tu_twin.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_twin.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('twin 编译失败')
    return exe


def main():
    txt = io.open(PKG, encoding='utf-8', newline='').read()
    # ⚠️ 分站点插桩必须按「原文里的第 k 次出现」定位，且从后往前改：
    #    站点 2/3/4 的原文一模一样（`uint64_t zz = RadiusFillBurn(nfull, a.o0, a.k);`），
    #    而替换文本**包含**原文 ⇒ 顺序 replace(old, new, 1) 会反复命中同一处
    #    （第一版就是这样把三个计数全叠在 fp32 门控臂上，读数全 0，2026-11-26 已修）。
    reps = []
    used = {}
    for i, (nm, old, expr) in enumerate(SITES):
        k = used.get(old, 0)
        pos = -1
        for _ in range(k + 1):
            pos = txt.find(old, pos + 1)
        assert pos >= 0, (nm, k)
        used[old] = k + 1
        reps.append((pos, 'FB_S(%d, %s); %s' % (i, expr, old), old))
    for pos, new, old in sorted(reps, key=lambda t: -t[0]):
        txt = txt[:pos] + new + txt[pos + len(old):]
    assert txt.count('FB_S(') == 7, txt.count('FB_S(')   # 7 个点（宏定义在 PRE 里，不在这段）
    ktwin = os.path.join(OUTD, 'k_twin.cpp')
    with io.open(ktwin, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    core = ab.SIM.extract_core(ktwin)
    ex = build_twin(core)
    print('twin 编译 OK（6 个站点已插桩）')
    print('')
    print('%-22s %-4s %-7s %-7s %-26s %-24s %s'
          % ('case', 'bn', 'm', 'SigmaBf', 'per-site bfull 0..5', 'calls 0..5', 'frac'))
    tot = 0
    rows = []
    for tag, lst, bn in (('suite', SUITE, 1), ('pc', PC, 40)):
        for (name, n_, m_, d, k, r, dt, ign, same, half) in lst:
            seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
            _nm, c = ab.case_of(name, n_, m_, d, k, r, ign=ign, dtype=dt, seed=seed,
                                same=same, half=half)
            o = os.path.join(OUTD, 'probe.%s.%s.txt' % (tag, name))
            rr, ee = ab.run(ex, c, o, bn)
            line = None
            for ln in (ee or '').split('\n'):
                if ln.startswith('FILLBURN '):
                    line = ln.strip()
                    break
            if rr is None or line is None:
                print('  [FAIL] %-22s %s' % (name, (ee or '')[:100]))
                continue
            if ONLY and ONLY == name:
                print('---- 全量 stderr for %s ----' % name)
                print(ee)
                print('---- end ----')
            q = [int(t) for t in line.split(' q=')[1].split(' c=')[0].split(',')]
            cl = [int(t) for t in line.split(' c=')[1].split(',')]
            m = int(line.split('m=')[1].split(' ')[0])
            vis = q[6]          # 站点 6 = 进 cells 分组的查询条数（分母探针，不计入 burn）
            sb = sum(q[0:6])
            rows.append((tag, name, bn, m, k, sb, q, cl))
            print('%-4s %-17s %-4d %-7d %-7d %-28s %-24s %s'
                  % (tag, name, bn, m, sb, ','.join(str(x) for x in q[0:7]),
                     ','.join(str(x) for x in cl),
                     ('%.4f' % (float(sb) / float(m))) if m else 'n/a'))
            if vis:
                print('     ^ cells-visits=%d (%.4f × m)' % (vis, float(vis) / float(m)))
        tot += len(lst)
    print('')
    print('共 %d 条用例；SigmaBf = 站点 0..5 的 bfull 之和 = 本用例"收满 k"的查询条数（全核累计）' % len(rows))
    print('站点：0 标量臂 / 1 倒扫臂 / 2 门控 fp32 / 3 门控 fp16 / 4 网格臂 / 5 cells 臂 / 6 cells 进组查询数（分母探针）')
    print('RESULT: %s' % ('PASS' if len(rows) == tot else 'FAIL'))
    return 0 if len(rows) == tot else 1


sys.exit(main())
