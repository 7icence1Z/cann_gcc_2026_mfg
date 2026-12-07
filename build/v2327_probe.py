# -*- coding: utf-8 -*-
"""v2327 前置探针（只插桩，不改包）：量 Stage5 里逐查询 __gm__ 标量写的真实规模。

回答三问：
  Q1 批内 `qi` 是否连续（决定 pCN 能否攒成 1 次 DataCopyPad）；
  Q2 哪些格真走 `kScal`（逐命中标量写回 `RADIUS_ROWSCAL`）⇒ 真实标量 GM 写规模；
  Q3 `pCN[qi]` 每核多少次、`ROWSCAL` 每核多少次。

用法：python -B build/v2327_probe.py [包名]
"""
import io
import os
import subprocess
import sys
import time
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as RS  # noqa: E402

ab = RS.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2324-csr-qbatch'
BN = 40

DECL = RS.DECL + (
    'static long long g_pcn = 0;        // pCN[qi]=cnt 标量 GM 存次数\n'
    'static long long g_qi_ok = 0;      // qi == qbase+q+tq（连续）\n'
    'static long long g_qi_bad = 0;     // qi != qbase+q+tq（散乱）\n'
    'static long long g_qi_span = 0;    // Σ(qi - (qbase+q+tq))  正值累加，估散乱幅度\n'
    'static long long g_rs5 = 0;        // Stage5 ROWSCAL 调用次数（每调用 kk 次标量 GM 存）\n'
    'static long long g_rs6 = 0;        // Stage6 ROWSCAL 调用次数\n'
    'static long long g_rs6n = 0;       // Stage6 ROWSCAL 槽数（kk*调用数）\n'
    'static long long g_kscal = 0;      // kScal 为真的核数\n'
    'static long long g_halo = 0;       // useHalo 核数\n'
    'static long long g_real = 0;       // real>0 标量兜底核数\n'
    'static long long g_cells = 0;      // 阶段 5 处理的格数\n'
)
DUMP = RS.DUMP + (
    '\nnamespace { struct V2327Dump { ~V2327Dump() {\n'
    '    fprintf(stderr, "PX pcn=%lld qiok=%lld qibad=%lld qispan=%lld rs5=%lld rs6=%lld '
    'rs6n=%lld kscal=%lld halo=%lld real=%lld cells=%lld\\n",\n'
    '        g_pcn, g_qi_ok, g_qi_bad, g_qi_span, g_rs5, g_rs6, g_rs6n, g_kscal, g_halo, g_real, g_cells);\n'
    '} } g_v2327_dump; }\n'
)

# --- 插桩（逐个 patch）---
SPOK_QI = ('PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S：`nhv[]` 全部可见\n'
           '                        for (int32_t tq = 0; tq < nb; ++tq) {\n'
           '                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));')
SPOK_QI_NEW = ('PipeBarrier<PIPE_ALL>();\n'
               '                        for (int32_t tq = 0; tq < nb; ++tq) {\n'
               '                            const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));\n'
               '                            { const int32_t _e = (int32_t)(qbase + q + tq);\n'
               '                              if ((int32_t)qi == _e) { __atomic_fetch_add(&g_qi_ok, 1, __ATOMIC_RELAXED); }\n'
               '                              else { __atomic_fetch_add(&g_qi_bad, 1, __ATOMIC_RELAXED);\n'
               '                                     if ((int32_t)qi > _e) { __atomic_fetch_add(&g_qi_span, (long long)((int32_t)qi - _e), __ATOMIC_RELAXED); } } }')

PCN = ('pCN[(uint32_t)qi] = (float)(int32_t)cnt;')
PCN_NEW = ('__atomic_fetch_add(&g_pcn, 1, __ATOMIC_RELAXED); pCN[(uint32_t)qi] = (float)(int32_t)cnt;')

RS5 = 'RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)t * kk8, kk);'
RS5_NEW = ('__atomic_fetch_add(&g_rs5, 1, __ATOMIC_RELAXED); ' + RS5)

RS6 = 'RADIUS_ROWSCAL(a.o0, (q0 + tb + r2) * kk, u.row32, (int64_t)r2 * kk8, kk);'
RS6_NEW = ('__atomic_fetch_add(&g_rs6, 1, __ATOMIC_RELAXED); '
           '__atomic_fetch_add(&g_rs6n, (long long)kk, __ATOMIC_RELAXED); ' + RS6)

KSCAL = 'stB = stBc; kScal = (kW && !stg); picked = true;'
KSCAL_NEW = ('stB = stBc; kScal = (kW && !stg); picked = true;\n'
             '                if (kScal) { __atomic_fetch_add(&g_kscal, 1, __ATOMIC_RELAXED); }')

HALO = 'if (useHalo) {'
HALO_NEW = ('if (useHalo) { __atomic_fetch_add(&g_halo, 1, __ATOMIC_RELAXED);')

CELLS = 'const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));'
CELLS_NEW = ('__atomic_fetch_add(&g_cells, 1, __ATOMIC_RELAXED); ' + CELLS)


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX'
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in RS.INJ:
        assert core.count(old) == 1, 'INJ ' + old[:50]
        core = core.replace(old, new)
    core = core.replace(SPOK_QI, SPOK_QI_NEW)
    assert core.count(PCN) >= 1
    core = core.replace(PCN, PCN_NEW)
    assert core.count(RS5) == 1, 'rs5'
    core = core.replace(RS5, RS5_NEW)
    assert core.count(RS6) == 1, 'rs6'
    core = core.replace(RS6, RS6_NEW)
    assert core.count(KSCAL) == 1, 'kscal'
    core = core.replace(KSCAL, KSCAL_NEW)
    core = core.replace(HALO, HALO_NEW)
    core = core.replace(CELLS, CELLS_NEW)
    parts = [
        '// auto (build/v2327_probe.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + DUMP,
    ]
    tag = '_px_' + pkg
    tu = os.path.join(RS.OUTD, '_tu%s.cpp' % tag)
    exe = os.path.join(RS.OUTD, '_%s.exe' % tag)
    os.makedirs(RS.OUTD, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe


CASES = [
    ('c4-n20480-m16384-k64', 20480, 16384, 2, 64, 'f32', 0, False),
    ('c6-n8192-m12288-k17',   8192, 12288, 2, 17, 'f32', 0, False),
    ('c6-n8192-m24576-k31',   8192, 24576, 2, 31, 'f32', 0, False),
    ('c3-n16384-m8192-k64',  16384,  8192, 2, 64, 'f16', 0, False),
    ('c5-n57344-m5120-k64d3', 57344, 5120, 3, 64, 'f16', 0, False),
]


def main():
    exe = build_exe(PKG)
    print('=' * 132)
    print('[v2327_probe] %s  bn=%d' % (PKG, BN))
    print('%-24s %-6s %-8s %-6s %-6s %-9s %-6s %-6s %-5s %-5s %-5s' % (
        'case', 'pcn', 'qi ok/bad', 'med_qi', 'rs5', 'rs6(槽)', 'kscal', 'halo', 'real', 'cells', 'diff'))
    for (name, n, m, d, k, dt, ign, same) in CASES:
        c = ab.case_of(name, n, m, d, k, 6.0, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=1, by=1, half=400)[1]
        out = os.path.join(RS.OUTD, 'px_%s.txt' % name)
        raw, err = ab.run(exe, c, out, BN)
        if raw is None:
            print('%-24s CRASH %s' % (name, (err or '')[-150:]))
            continue
        ok, msg, det = RS.cmp_gold(raw, c)
        st = RS.parse_all(err)
        for ln in (err or '').split('\n'):
            if ln.startswith('PX '):
                for it in ln[3:].split():
                    kv = it.split('=', 1)
                    if len(kv) == 2:
                        try:
                            st[kv[0]] = int(kv[1])
                        except ValueError:
                            pass
        tot = st.get('qiok', 0) + st.get('qibad', 0)
        frac = (100.0 * st.get('qiok', 0) / tot) if tot else 0.0
        print('%-24s %-6d %5d/%-6d %5.1f%% %-6d %-9s %-6d %-6d %-5d %-5d %-5s' % (
            name, st.get('pcn', 0), st.get('qiok', 0), st.get('qibad', 0), frac,
            st.get('rs5', 0), '%d(%d)' % (st.get('rs6', 0), st.get('rs6n', 0)),
            st.get('kscal', 0), st.get('halo', 0), st.get('real', 0), st.get('cells', 0),
            'OK' if ok else 'DIFF'))
        print('     └ 散乱幅度 Σ(qi-e)=%d（%s）  golden %s' % (
            st.get('qispan', 0), msg, det[:40]))
    print('=' * 132)


if __name__ == '__main__':
    main()
