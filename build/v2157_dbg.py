# -*- coding: utf-8 -*-
"""Ad-hoc instrumented build of the CSR arm (debug only, writes nothing into the package).

Usage: python -X utf8 -B build/v2157_dbg.py n m k [r] [d] [bn]
Prints the gate the arm bails out at, or the picked layout, plus the crash point.
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
KERNEL = os.path.join(ROOT, 'ops', 'radius',
                      os.environ.get('PKG', 'v2157-c6-csr-optc'),
                      'op_kernel', 'radius.cpp')
if os.environ.get('RAW'):
    PATCH_ENABLE = False
else:
    PATCH_ENABLE = True
OUTD = os.path.join(ROOT, 'build', 'v2157_verify_out')
os.makedirs(OUTD, exist_ok=True)

# --- 临时诊断补丁（只有 DBGX=1 才注入；不写回包文件）---
PATCH_DBG = []
if os.environ.get('DBGX') == '1':
    PATCH_DBG = [
        ('    const int32_t ph = (int32_t)((((uint64_t)gp + (uint64_t)off * 8ull) & 31ull) >> 3);',
         '    const int32_t ph = (int32_t)((((uint64_t)gp + (uint64_t)off * 8ull) & 31ull) >> 3);\n'
         '    { g_ring[g_rp & 255u] = (long long)((char*)gp + off * 8) ;'
         ' g_ring2[g_rp & 255u] = ((long long)n << 32) | (long long)(uint32_t)off;'
         ' g_rp = g_rp + 1u; }'),
    ]
if os.environ.get('DBGX') == '11':
    PATCH_DBG = [
        ('} else if (real > 0 && useHalo) {',
         '} else if (real > 0 && useHalo) {\n                std::printf("[dbg] S5B\\n");'),
        ('} else if (real > 0) {',
         '} else if (real > 0) {\n                std::printf("[dbg] S5C\\n");'),
        ('RadiusRow64Out(gO1, a.o1, qi * kk, u.row64()[(uint32_t)(tq * kk8)], (int32_t)kk);',
         '{ std::printf("[dbg] S5A\\n"); } '
         'RadiusRow64Out(gO1, a.o1, qi * kk, u.row64()[(uint32_t)(tq * kk8)], (int32_t)kk);'),
        ('RadiusRow64Out(gO1, a.o1, qi * kk, u.row64()[(uint32_t)(t * kk8)], (int32_t)kk);',
         '{ std::printf("[dbg] S5D\\n"); } '
         'RadiusRow64Out(gO1, a.o1, qi * kk, u.row64()[(uint32_t)(t * kk8)], (int32_t)kk);'),
        ('RadiusRowWriteG0(gO0, a.o0, ida, u.row64(), nb, (int32_t)kk, (int32_t)kk8);',
         '{ std::printf("[dbg] S6\\n"); } '
         'RadiusRowWriteG0(gO0, a.o0, ida, u.row64(), nb, (int32_t)kk, (int32_t)kk8);'),
    ]
if os.environ.get('DBGX') == '13':
    _o = 'RadiusRowWriteG0(gO0, a.o0, u.sramp, u.row64(), nb, (int32_t)kk, (int32_t)kk8);'
    _n = ('{ if (tb == 0) { std::printf("[dbg] SQ bid=%d q0=%lld gq=%d qf=%d sr=%d nb=%d\\n",'
          ' (int)a.bid, (long long)q0, (int)gQJ.GetValue((uint32_t)(q0 + 8)),'
          ' (int)(int32_t)u.qif.GetValue(8u), (int)u.sramp.GetValue(8u), (int)nb); } } '
          + _o)
    PATCH_DBG = [(_o, _n)]
if os.environ.get('DBGX') == '10':
    _o = '            DataCopyPad(u.qif, gQJ[(uint32_t)(q0 + tb)], {1u, (uint32_t)(nb8r * 4u), 0u, 0u, 0u}, padF);'
    _n = _o + '\n' + (
        '            if (tb == 0) { std::printf("[dbg] GMQ bid=%d q0=%lld gm0=%.1f gm1=%.1f qf0=%.1f qf1=%.1f\\n",'
        ' (int)a.bid, (long long)q0, (double)gQJ.GetValue((uint32_t)q0),'
        ' (double)gQJ.GetValue((uint32_t)(q0 + 1)), (double)u.qif.GetValue(0u),'
        ' (double)u.qif.GetValue(1u)); }')
    PATCH_DBG = [(_o, _n)]
if os.environ.get('DBGX') == '9':
    _o = '        if (rid < 0 || rid > 1000000) { continue; }'
    _n = ('        if (rid < 0 || rid > 1000000) { std::printf("[dbg] GBAD nb=%d r2=%d id0=%d idb=%d idl=%d\\n",'
          ' nb, r2, (int)ida.GetValue(0u), (int)ida.GetValue((uint32_t)r2),'
          ' (int)ida.GetValue((uint32_t)((nb > 0) ? (nb - 1) : 0))); continue; }')
    PATCH_DBG = [(_o, _n)]
if os.environ.get('DBGX') == '8':
    _o = '        RadiusRow64Out(gt, gp, rid * (int64_t)kk, src[(uint32_t)(r2 * kk8)], kk);'
    _n = ('        if (r2 == 0) { std::printf("[dbg] PTR r64=%p r32=%p qif=%p hits_o=%d d64=%.0f\\n",'
          ' (void*)src.p, (void*)(src.p), (void*)qif.p, 0,'
          ' (double)((char*)src.p - (char*)qif.p)); }\n') + _o
    PATCH_DBG = [(_o, _n)]
if os.environ.get('DBGX') == '7':
    _o = '        RadiusRow64Out(gt, gp, rid * (int64_t)kk, src[(uint32_t)(r2 * kk8)], kk);'
    _n = ('        if (r2 == 0) { std::printf("[dbg] HEL nb=%d kk=%d q0s=%.0f q6=%.0f rid0=%lld\\n",'
          ' nb, kk, (double)qif.GetValue(0u), (double)qif.GetValue(6u), (long long)rid); }\n') + _o
    PATCH_DBG = [(_o, _n)]
if os.environ.get('DBGX') == '6':
    _o = '            PipeBarrier<PIPE_ALL>();              // S 补 -1 / V 铺 qi → 读 row32'
    _n = ('            { std::printf("[dbg] POSTB bid=%d q0=%lld nb=%d v0=%.0f v6=%.0f v22=%.0f\\n",'
          ' (int)a.bid, (long long)q0, nb, (double)u.qif.GetValue(0u),'
          ' (double)u.qif.GetValue(6u), (double)u.qif.GetValue(22u)); }\n') + _o
    PATCH_DBG = [(_o, _n)]
if os.environ.get('DBGX') == '5':
    _o = '        RadiusRow64Out(gt, gp, rid * (int64_t)kk, src[(uint32_t)(r2 * kk8)], kk);'
    _n = ('        if (rid < 0 || rid > 5000) { std::printf("[dbg] RIDBAD r2=%d rid=%lld kk=%d kk8=%d nb=%d tb=%d\\n",'
          ' r2, (long long)rid, kk, kk8, nb, tb); }\n') + _o
    PATCH_DBG = [(_o, _n)]
if os.environ.get('DBGX') == '4':
    _o = '            DataCopyPad(u.qif, gQJ[(uint32_t)(q0 + tb)], {1u, (uint32_t)(nb * 4), 0u, 0u, 0u}, padF);'
    _n = _o + '\n' + (
        '            if (tb == 0) {'
        ' std::printf("[dbg] QJ bid=%d q0=%lld nb=%d v0=%.0f v2=%.0f v6=%.0f v=%p\\n",'
        ' (int)a.bid, (long long)q0, nb,'
        ' (double)u.qif.GetValue(0u), (double)u.qif.GetValue(2u),'
        ' (double)u.qif.GetValue(6u), (void*)gQJ.p); }')
    PATCH_DBG = [(_o, _n)]
if os.environ.get('DBGX') == '2':
    #   假设检验：`RadiusRowWriteG0` 整体空转（只保留 id 读取）⇒ 若崩点消失，崩在逐行写里
    PATCH_DBG = [
        ('        RadiusRow64Out(gt, gp, rid * (int64_t)kk, src[(uint32_t)(r2 * kk8)], kk);',
         '        if (rid < 0) { gp[0] = rid; }'),
    ]
if os.environ.get('DBGX') == '3':
    #   假设检验：保留逐行写，但把 `Cast`→`RadiusRowWriteG0` 中间那句 id 读取换成 0
    PATCH_DBG = [
        ('        const int64_t rid = (int64_t)(int32_t)qif.GetValue((uint32_t)(tb + r2));',
         '        const int64_t rid = (int64_t)r2;'),
    ]

spec = importlib.util.spec_from_file_location('_v21', os.path.join(ROOT, 'build', 'v2121_verify.py'))
v21 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v21)
ab, ch = v21.ab, v21.ch

PATCH = [
    ('                            DataCopyPad(gO1[(uint32_t)(qi * kk)], '
     'u.row64()[(uint32_t)(tq * kk8)],\n'
     '                                        {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});',
     '                            std::printf("[dbg] S5O1 qi=%lld pos=%lld q0=%lld tq=%d nb=%d '
     'nq=%lld\\n", (long long)qi, (long long)(qbase + q + tq), (long long)q0, tq, nb, '
     '(long long)nq);\n'
     '                            DataCopyPad(gO1[(uint32_t)(qi * kk)], '
     'u.row64()[(uint32_t)(tq * kk8)],\n'
     '                                        {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});'),
    ('                            DataCopyPad(gST[(uint32_t)((qi - q0) * rst)], '
     'u.row32[(uint32_t)(tq * kk8)],\n'
     '                                        {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});',
     '                            std::printf("[dbg] S5ST qi=%lld q0=%lld tq=%d nb=%d kk8=%d '
     'rst=%d gst=%p src=%p nq=%lld\\n", (long long)qi, (long long)q0, tq, nb, kk8, rst, '
     '(void*)gST.p, (void*)u.row32.p, (long long)nq);\n'
     '                            DataCopyPad(gST[(uint32_t)((qi - q0) * rst)], '
     'u.row32[(uint32_t)(tq * kk8)],\n'
     '                                        {1u, (uint32_t)(rst * 4), 0u, 0u, 0u});'),
    ('    gST.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t *>(b0 + stOff));',
     '    gST.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t *>(b0 + stOff));\n'
     '    std::printf("[dbg] C bid=%d stOff=%llu stB=%llu gO=%llu o0=%p o1=%p b0=%p b1=%p '
     'nq=%lld nqMax=%lld rst=%d q0=%lld\\n", (int)a.bid, (unsigned long long)stOff, '
     '(unsigned long long)stB, (unsigned long long)((uint64_t)m * (uint64_t)kk * 8ull), '
     '(void*)a.o0, (void*)a.o1, (void*)b0, (void*)b1, (long long)nq, (long long)nqMax, '
     '(int)rst, (long long)q0);'),
    ('    if (a.seg || a.bn != 40) { return false; }',
     '    std::printf("[dbg] ENTER bid=%d m=%lld n=%lld k=%lld bn=%lld seg=%d\\n", (int)a.bid, '
     '(long long)a.m, (long long)a.n, (long long)a.k, (long long)a.bn, (int)a.seg);\n'
     '    if (a.seg || a.bn != 40) { return false; }'),
    ('    if (kAny && (a.m > 163840)) { return false; }',
     '    if (kAny && (a.m > 163840)) { std::printf("[dbg] REJ m163840\\n"); return false; }\n'
     '    std::printf("[dbg] P1 bid=%d kAny=%d kW=%d kAln=%d\\n", (int)a.bid, (int)kAny, '
     '(int)kW, (int)kAln);'),
    ('    if (npt <= 0 || nq <= 0) { return false; }',
     '    if (npt <= 0 || nq <= 0) { std::printf("[dbg] REJ npt/nq bid=%d npt=%lld nq=%lld\\n", '
     '(int)a.bid, (long long)npt, (long long)nq); return false; }\n'
     '    std::printf("[dbg] P2 bid=%d npt=%lld nq=%lld\\n", (int)a.bid, (long long)npt, '
     '(long long)nq);'),
    ('    if (nqMax > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }',
     '    if (nqMax > (int64_t)RadiusCsrUB<DD>::pcap) { std::printf("[dbg] REJ nqMax bid=%d '
     'nqMax=%lld pcap=%d\\n", (int)a.bid, (long long)nqMax, (int)RadiusCsrUB<DD>::pcap); '
     'return false; }'),
    ('const uint64_t stB = kW ? ((4ull * (uint64_t)rst * (uint64_t)nqMax + 31ull) & ~31ull) : 0ull;',
     'const uint64_t stB = kW ? ((4ull * (uint64_t)rst * (uint64_t)nqMax + 31ull) & ~31ull) : 0ull;\n'
     '    std::printf("[dbg] A bid=%d npt=%lld nq=%lld q0=%lld q1=%lld nqMax=%lld stB=%llu '
     'qa=%d rst=%d kAny=%d kW=%d\\n", (int)a.bid, (long long)npt, (long long)nq, '
     '(long long)q0, (long long)q1, (long long)nqMax, (unsigned long long)stB, (int)qa, '
     '(int)rst, (int)kAny, (int)kW);'),
    ('if (!picked) { return false; }                        // 判据与核号无关',
     'if (!picked) { std::printf("[dbg] REJ picked bid=%d\\n", (int)a.bid); return false; } '
     '// 判据与核号无关'),
    ('const uint64_t stOff = o; o += stB;   // [v2157] 垫存区恒在（`!kW` 时 stB==0 ⇒ 偏移不变）',
     'const uint64_t stOff = o; o += stB;   // [v2157] 垫存区恒在（`!kW` 时 stB==0 ⇒ 偏移不变）\n'
     '    std::printf("[dbg] B bid=%d G=%d C=%d hInO1=%d qInO0=%d o=%llu o1=%llu stOff=%llu '
     'ubEnd(after)=%llu\\n", (int)a.bid, (int)G, (int)C, (int)hInO1, (int)qInO0, '
     '(unsigned long long)o, (unsigned long long)o1, (unsigned long long)stOff, '
     '(unsigned long long)o);'),
    ('if (bad) { return false; }                    // 退化网格：40 核一致回退',
     'if (bad) { std::printf("[dbg] REJ bad-grid bid=%d\\n", (int)a.bid); return false; } '
     '// 退化网格'),
]


def build(bn40=True):
    with io.open(os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h'),
                 encoding='utf-8', newline='') as f:
        shim = f.read()
    for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
        shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
    probe = ch.PROBE_STUB
    a1 = 'static thread_local long long g_pb2[8] = {0};'
    a2 = '    if (id >= 16) { if (id < 24) { g_pb2[id - 16] += v; } return; }'
    probe = probe.replace(a1, a1 + '\nstatic thread_local long long g_aln32 = 0;')
    probe = probe.replace(a2, '    if (id == 24) { ++g_aln32; std::fprintf(stderr, "@ALN32 '
                              'resid=%d\\n", v); return; }\n' + a2)
    shim += ch.SORT_STUB.replace(ch.PROBE_STUB, probe)
    core = ab.SIM.extract_core(KERNEL)
    _cp_old = ('    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);\n'
               '    for (uint32_t i = 0; i < n; ++i) { dst.p[i] = src.p[i]; }')
    _cp_new = ('    const uint32_t n = p.blockLen / (uint32_t)sizeof(T);\n'
               '    g_cp_dst = (void*)dst.p; g_cp_src = (void*)src.p; g_cp_n = n;\n'
               '    for (uint32_t i = 0; i < n; ++i) { dst.p[i] = src.p[i]; }')
    SLK = 8388608
    drv_old = ('    std::vector<int64_t> out((size_t)(m * k * 2 + 16), (int64_t)-999);\n'
               '    int64_t *o0p = (int64_t *)((((uintptr_t)out.data()) + 63u) & ~(uintptr_t)63u);')
    drv_new = ('    static std::vector<int64_t> out((size_t)(m * k * 2) + (size_t)%d + 16, '
               '(int64_t)-999);\n'
               '    int64_t *o0p = (int64_t *)((((uintptr_t)out.data()) + 63u) & ~(uintptr_t)63u) '
               '+ %d;' % (2 * SLK, SLK))
    drv_tail_old = '    std::fwrite(o0p, sizeof(int64_t), (size_t)(m * k * 2), fp);'
    drv_tail_new = (
        '    { long long pre_n = 0, pre_max = 0, post_n = 0, post_max = 0;\n'
        '      for (long long t = 1; t <= %d; ++t) { if (o0p[-t] != -999) { ++pre_n; pre_max = t;'
        ' if (pre_n < 3) { std::fprintf(stderr, "[dbg] PRE -%%lld = %%lld\\n", t,'
        ' (long long)o0p[-t]); } } }\n'
        '      for (long long t = 0; t < %d; ++t) { if (o0p[(size_t)(m * k * 2) + t] != -999)'
        ' { ++post_n; post_max = t; if (post_n < 3) { std::fprintf(stderr,'
        ' "[dbg] POST +%%lld = %%lld\\n", t, (long long)o0p[(size_t)(m * k * 2) + t]); } } }\n'
        '      std::fprintf(stderr, "[dbg] SLACK pre_n=%%lld pre_max=%%lld post_n=%%lld'
        ' post_max=%%lld\\n", pre_n, pre_max, post_n, post_max); }\n'
        '    std::fwrite(o0p, sizeof(int64_t), (size_t)(m * k * 2), fp);') % (SLK, SLK)
    drv = ch.DRV
    if drv.count(drv_old) == 1 and drv.count(drv_tail_old) == 1:
        drv = drv.replace(drv_old, drv_new).replace(drv_tail_old, drv_tail_new)
    else:
        print('WARN drvpatch %d %d' % (drv.count(drv_old), drv.count(drv_tail_old)))
    VEH = (
        '#include <windows.h>\n'
        'static thread_local void* g_cp_dst = 0;\n'
        'static thread_local void* g_cp_src = 0;\n'
        'static thread_local unsigned g_cp_n = 0;\n'
        'static thread_local long long g_ring[256] = {0};\n'
        'static thread_local long long g_ring2[256] = {0};\n'
        'static thread_local unsigned g_rp = 0;\n'
        'static LONG CALLBACK RadiusVeh(PEXCEPTION_POINTERS ep) {\n'
        '    if (ep->ExceptionRecord->ExceptionCode == EXCEPTION_ACCESS_VIOLATION) {\n'
        '        std::fprintf(stderr, "[dbg] FAULT addr=%p dst=%p src=%p n=%u\\n",\n'
        '            (void*)ep->ExceptionRecord->ExceptionInformation[1],\n'
        '            g_cp_dst, g_cp_src, g_cp_n);\n'
        '        std::fprintf(stderr, "[dbg] rp=%u\\n", g_rp);\n'
        '        for (int i = 0; i < 20; ++i) {\n'
        '            unsigned k2 = (g_rp + 256u - 20u + (unsigned)i) & 255u;\n'
        '            std::fprintf(stderr, "[dbg] ring[%d]=%p n=%d off=%u\\n", i,\n'
        '                (void*)g_ring[k2], (int)(g_ring2[k2] >> 32),\n'
        '                (unsigned)(g_ring2[k2] & 0xffffffffll));\n'
        '        }\n'
        '    }\n'
        '    return EXCEPTION_CONTINUE_SEARCH;\n'
        '}\n'
        'struct RadiusVehInit { RadiusVehInit() { AddVectoredExceptionHandler(1, RadiusVeh);\n'
        '    std::setvbuf(stdout, 0, _IONBF, 0); std::setvbuf(stderr, 0, _IONBF, 0); } };\n'
        'static RadiusVehInit g_radiusVehInit;\n')
    ALLP = list(PATCH) + PATCH_DBG
    if PATCH_ENABLE:
        for old, new in ALLP:
            if core.count(old) != 1:
                print('WARN anchor %r count=%d (skipped)' % (old[:40], core.count(old)))
                continue
            core = core.replace(old, new)
    if shim.count(_cp_old) == 1:
        shim = shim.replace(_cp_old, _cp_new)
    else:
        print('WARN cpshim count=%d' % shim.count(_cp_old))
    parts = ['#include <cstdio>', VEH, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', '#define RADIUS_PROBE 1',
             core, drv]
    tu = os.path.join(OUTD, '_tu_dbg.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    flags = os.environ.get('DBGFLAGS', '-O2').split()
    exe = os.path.join(OUTD, '_dbg%s.exe' % (os.environ.get('DBGTAG', '')))
    p = subprocess.run([ab.GXX] + flags + ['-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile failed')
    return exe


if __name__ == '__main__':
    a = sys.argv[1:]
    n, m, k = int(a[0]), int(a[1]), int(a[2])
    r = a[3] if len(a) > 3 else '0.126'
    d = a[4] if len(a) > 4 else '2'
    exe = build()
    out = os.path.join(OUTD, 'dbg.bin')
    cmd = [exe, out, str(n), str(m), d, str(k), r, '0', '0', '0', '0']
    print('run:', ' '.join(cmd))
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    lines = (p.stdout or '').splitlines() + (p.stderr or '').splitlines()
    keep = [x for x in lines if '[dbg]' in x or 'CSR ' in x or '@ALN32' in x or 'DEADLOCK' in x]
    uniq = []
    for x in keep:
        if x not in uniq:
            uniq.append(x)
    print('\n'.join(uniq[:400]))
    print('exit=%s  (distinct lines=%d)' % (p.returncode, len(uniq)))
