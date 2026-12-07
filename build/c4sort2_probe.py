# -*- coding: utf-8 -*-
"""c4sort2_probe：只读地在 c4 形状上数「阶段 5 到底走了哪条排序臂」的**真执行次数**。

目的（Q4/Q5/Q6）：不靠推理，直接数
  cells      —— 进入 `if (real>0 && al64<=pcap)` 的（核,格）次数
  alsum      —— Σal（池长）
  okq/oknh   —— spOK 分行批路径处理了几条查询 / Σnh
  batches/nbsum —— spOK 路径的批数 / Σnb
  scalq/scalelem —— **标量插入排序**的「查询次数 / 元素访问次数」（c4 若为 0 即证明不走它）
  qsq        —— 96-lane TOP-2 小排序臂次数
不改任何冻结文件；shim 补丁复用 build/laneprobe.py 的 patch_shim()（只 import，不改它）。
用法：python -X utf8 -B build/c4sort2_probe.py [包名]
"""
import io
import os
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS          # noqa: E402
import laneprobe as LP          # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2335-us4-fma'
BN = 40

DECL2 = LP.DECL4 + (
    'static long long g_s_cells = 0, g_s_alsum = 0;\n'
    'static long long g_s_okq = 0, g_s_oknh = 0, g_s_batches = 0, g_s_nbsum = 0;\n'
    'static long long g_s_scalq = 0, g_s_scalelem = 0, g_s_qsq = 0;\n')

DUMP2 = LP.DUMP4 + (
    '\nnamespace { struct Sort2Dump { ~Sort2Dump() {\n'
    '    fprintf(stderr, "STAT cells=%lld alsum=%lld okq=%lld oknh=%lld batches=%lld "\n'
    '        "nbsum=%lld scalq=%lld scalelem=%lld qsq=%lld\\n",\n'
    '        g_s_cells, g_s_alsum, g_s_okq, g_s_oknh, g_s_batches, g_s_nbsum,\n'
    '        g_s_scalq, g_s_scalelem, g_s_qsq);\n'
    '} } g_sort2_dump; }\n')

INJ2 = [
    ('const uint32_t al = (uint32_t)al64;   // [v2041] 排池长度 = 池长（不再写死 256）',
     '__atomic_fetch_add(&g_s_cells, 1LL, __ATOMIC_RELAXED);\n'
     '            __atomic_fetch_add(&g_s_alsum, (long long)al64, __ATOMIC_RELAXED);\n'
     '            const uint32_t al = (uint32_t)al64;   // [v2041] 排池长度 = 池长（不再写死 256）'),
    ('const int32_t w = nb * as;',
     '__atomic_fetch_add(&g_s_batches, 1LL, __ATOMIC_RELAXED);\n'
     '                    __atomic_fetch_add(&g_s_nbsum, (long long)nb, __ATOMIC_RELAXED);\n'
     '                    const int32_t w = nb * as;'),
    ('const int32_t nhx = (int32_t)nhv[tq];',
     '__atomic_fetch_add(&g_s_okq, 1LL, __ATOMIC_RELAXED);\n'
     '                            __atomic_fetch_add(&g_s_oknh, (long long)nhv[tq], __ATOMIC_RELAXED);\n'
     '                            const int32_t nhx = (int32_t)nhv[tq];'),
    ('if (qsArm && (nhx > 0) && (nhx <= 96)) {',
     'if (qsArm && (nhx > 0) && (nhx <= 96)) { __atomic_fetch_add(&g_s_qsq, 1LL, __ATOMIC_RELAXED);'),
    ('for (int32_t t = 0; t < nhx; ++t) {',
     'for (int32_t t = 0; t < nhx; ++t) { '
     '__atomic_fetch_add(&g_s_scalq, (t == 0) ? 1LL : 0LL, __ATOMIC_RELAXED);'),
    ('const int32_t jj = (int32_t)RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t));',
     '__atomic_fetch_add(&g_s_scalelem, 1LL, __ATOMIC_RELAXED);\n'
     '                        const int32_t jj = (int32_t)RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t));'),
]


def build(pkg, sb, st):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        assert core.count(old) == 1, 'INJ: %s' % old[:60]
        core = core.replace(old, new)
    for old, new in INJ2:
        n = core.count(old)
        assert n == 1, 'INJ2 锚点命中 %d 次: %r' % (n, old[:70])
        core = core.replace(old, new)
    parts = [
        '// auto (build/c4sort2_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL2, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', sb, st,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP2,
    ]
    tu = os.path.join(RS.OUTD, '_tu_sort2_%s.cpp' % pkg)
    exe = os.path.join(RS.OUTD, '_sort2_%s.exe' % pkg)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    import subprocess
    r = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', tu, '-o', exe],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-4000:])
        raise SystemExit('compile failed')
    print('[build] %s  (%d B)' % (exe, os.path.getsize(exe)))
    return exe


def main():
    sb, st = LP.patch_shim()
    exe = build(PKG, sb, st)
    nm, n, m, d, k, r, dt, ign, same, us = LP.CASES[0]
    c = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt,
                   seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                   same=same, bx=1, by=1, half=400)[1]
    out = os.path.join(RS.OUTD, 'sort2_%s.txt' % nm)
    raw2, err = ab.run(exe, c, out, BN)
    if raw2 is None:
        print('CRASH %s' % (err or '')[-400:])
        raise SystemExit(1)
    ok, msg, det = RS.cmp_gold(raw2, c)
    pa = RS.parse_all(err)
    lane = vec = -1
    for ln in (err or '').split('\n'):
        if ln.startswith('LANE '):
            for it in ln[5:].split():
                kv = it.split('=', 1)
                if kv[0] == 'total':
                    lane = int(kv[1])
                elif kv[0] == 'vec':
                    vec = int(kv[1])
    print('pkg=%s case=%s ok=%s lane=%d vec=%d' % (PKG, nm, 'PASS' if ok else 'FAIL', lane, vec))
    print('[SORT2] ' + '  '.join('%s=%s' % (kk, pa.get(kk)) for kk in
          ('cells', 'alsum', 'okq', 'oknh', 'batches', 'nbsum', 'scalq', 'scalelem', 'qsq',
           'spok', 'poolg', 'qsarm', 'gmsk', 'dc', 'csrok', 'csrno')))
    if pa.get('cells'):
        print('        mean_al=%.1f  mean_nb=%.2f  mean_nh(spOK)=%.1f  scal_per_cell=%s'
              % (pa['alsum'] / float(pa['cells']), pa['nbsum'] / float(max(1, pa['batches'])),
                 pa['oknh'] / float(max(1, pa['okq'])),
                 'n/a' if not pa.get('cells') else '%.2f' % (pa['scalq'] / float(pa['cells']))))
    if not ok:
        print('DIFF %s %s' % (msg, det))
    return 0


if __name__ == '__main__':
    sys.exit(main())
