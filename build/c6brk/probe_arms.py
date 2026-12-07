# -*- coding: utf-8 -*-
"""probe_arms —— c6 形状的**臂归属**诊断（只在本脚本生成的 TU 里插桩，ops/ 一字节不动）。

回答三个问题：
  ① `n=1960 / k=32 / m=15232 / bn=40` 这一格到底进了哪条臂（QC / UB / T4 / GS / GX）？
  ② `RadiusTile4Scan` 是被**哪一条** `return false` 挡掉的（逐 return 计数，编号见打印的源码尾巴）？
  ③ 新臂 `RadiusTile4GX` 的 **ok** 计数（40 核合计）。

用法：
  python -X utf8 -B build/c6brk/probe_arms.py v2595-c6gxw
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)

spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab
OUT = os.path.join(ROOT, 'build', 'c6brk', 'out')
os.makedirs(OUT, exist_ok=True)

DECL = ('static long long g_qc = 0, g_ub = 0, g_t4 = 0, g_gs = 0, g_gx = 0, g_gxok = 0;\n'
        'static long long g_t4f[64];\n')

A_QC = '    const int64_t slots=a.m*a.k;'
A_UB = '    if constexpr (DD != 2 || FP16) { return false; } else {'
A_T4 = '        if (n < 1024 || n > 65536) { return false; }'
A_GS = '    const bool segGate = ((qs1 - qs0) * a.k > (int64_t)4096);'
A_GX = '                if (RadiusTile4GX<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
A_GXNEW = ('                { if (RadiusTile4GX<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { '
           '__atomic_fetch_add(&g_gxok, 1, __ATOMIC_RELAXED); return; } }')

T4_START = 'bool RadiusTile4Scan('
T4_END = '\n    return true;\n    }\n}\n'

CASES = [
    ('c6-n1960-k32-r2.0', 1960, 15232, 32, 2.0),
    ('c6-n2048-k32-r0.1', 2048, 4096, 32, 0.1),
]


def main(argv):
    pkg = argv[1] if len(argv) > 1 else 'v2595-c6gxw'
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))

    for anch, ins in ((A_QC, 'qc'), (A_UB, 'ub'), (A_GS, 'gs')):
        if core.count(anch) != 1:
            print('[probe] 臂锚点命中 %d：%r' % (core.count(anch), anch[:50]))
            return 2
        core = core.replace(anch, '    __atomic_fetch_add(&g_%s, 1, __ATOMIC_RELAXED);\n%s' % (ins, anch))
    if core.count(A_T4) != 1:
        print('[probe] T4 锚点命中 %d' % core.count(A_T4))
        return 2
    core = core.replace(A_T4, '        __atomic_fetch_add(&g_t4, 1, __ATOMIC_RELAXED);\n' + A_T4)
    if core.count(A_GX) != 1:
        print('[probe] GX 调用点命中 %d' % core.count(A_GX))
        return 2
    core = core.replace(A_GX, A_GXNEW)

    i0 = core.index(T4_START)
    i1 = core.index(T4_END, i0)
    seg = core[i0:i1]
    idx = 0
    pos = 0
    tails = []
    while True:
        p = seg.find('return false;', pos)
        if p < 0:
            break
        tails.append(seg[max(0, p - 70):p].replace('\n', ' ')[-66:])
        ins = '{ __atomic_fetch_add(&g_t4f[%d], 1, __ATOMIC_RELAXED); return false; }' % idx
        seg = seg[:p] + ins + seg[p + 13:]
        pos = p + len(ins)
        idx += 1
    core = core[:i0] + seg + core[i1:]
    nf = idx
    print('[probe] RadiusTile4Scan 内 %d 条 return false 已编号' % nf)
    for i, t in enumerate(tails):
        if i < 20:
            print('   #%-2d %s' % (i, t))
    fmt = ' '.join('%lld' for _ in range(nf))
    args = ', '.join('g_t4f[%d]' % i for i in range(nf))
    line = ('    fprintf(stderr, "ARM qc=%lld ub=%lld t4=%lld gs=%lld gx=%lld gxok=%lld | T4GATE '
            + fmt + '\\n",\n        g_qc, g_ub, g_t4, g_gs, g_gx, g_gxok' + (', ' + args if nf else '')
            + ');\n')
    junk = [l for l in line.split('\n') if l.__len__() > 900]
    if junk:
        print('[probe] 行过长，分成多行')
        chunks = [args.split(', ')[k:k + 20] for k in range(0, max(nf, 1), 20)]
        body = []
        for c in chunks:
            body.append('        ' + ', '.join(c))
        line = ('    fprintf(stderr, "ARM qc=%lld ub=%lld t4=%lld gs=%lld gx=%lld gxok=%lld | T4GATE '
                + fmt + '\\n",\n        g_qc, g_ub, g_t4, g_gs, g_gx, g_gxok,\n'
                + ',\n'.join(body) + ');\n')
    dold = '} } g_v2202_dump; }'
    j = rs.DUMP.rindex(dold)
    dumpfull = rs.DUMP[:j] + line + rs.DUMP[j:]

    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1
        drv = drv.replace(old, new)
    parts = ['// probe_arms %s' % pkg, '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             '#include <cstdio>\n' + rs.DECL + DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, rs.RUNTIME, drv + dumpfull]
    tu = os.path.join(OUT, '_tu_arms_%s.cpp' % pkg)
    exe = os.path.join(OUT, '_arms_%s.exe' % pkg)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        print('\n'.join(errs[:12]))
        return 3
    print('[probe] 编译 OK')
    for name, n, m, k, r in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, 'arms_%s_%s.txt' % (pkg, name))
        raw, err = ab.run(exe, case, out, 40, 0, 1, 0)
        if raw is None:
            print('%-18s CRASH %s' % (name, (err or '')[-120:]))
            continue
        ok, msg, det = rs.cmp_gold(raw, case)
        st = rs.parse_all(err)
        g = lambda key: int(st.get(key, 0) or 0)
        gates = [g('T4GATE_%d' % i) for i in range(nf)]
        hot = [(i, v) for i, v in enumerate(gates) if v]
        print('%-18s %-4s qc=%d ub=%d t4=%d gs=%d gx=%d gxok=%d | 挡门 return#%s'
              % (name, 'OK' if ok else 'BAD', g('qc'), g('ub'), g('t4'), g('gs'),
                 g('gx'), g('gxok'), hot))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
