# -*- coding: utf-8 -*-
"""v1988 · 双格共享载入（改动 A）的真机拓扑插桩：bn=40 下每核 `ok=0/1` 计数 + Σnq == m 校验。

AGENTS.md ⑳ 要求「依赖每核工作量的分支必须另跑 bn=40 并报每核 ok 计数」。本脚本在**不碰包内源码**
的前提下，把包内 `op_kernel/radius.cpp` 读进内存、注入若干 `fprintf(stderr, ...)` 探针，写到
`build/research/2dtile/_dbg/k_dbg.cpp`（临时件，不进门禁），再用 ab2dt 的组合器编成可执行文件跑。

用法： python -B build/v1988_pc_instr.py [包名] [bn]
输出： 每用例一行汇总 + dual 路径的 size/used 分布。
"""
import importlib.util
import io
import os
import re
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')

ROOT = os.path.abspath('.')
HERE = os.path.join(ROOT, 'build')
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

PKGNAME = sys.argv[1] if len(sys.argv) > 1 else 'v1988-c4c6-boost'
BN = int(sys.argv[2]) if len(sys.argv) > 2 else 40
PKG = os.path.join(ROOT, 'ops', 'radius', PKGNAME)
OUTD = os.path.join(HERE, 'research', '2dtile', '_dbg')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_instr_case.txt')

# 与 build/v1032_pc.py 完全一致的 8 个用例（冻结脚本不可改，这里逐字抄形状）
CASES = [
    ('cells-c4like-k64',     20000, 6000, 2,  64, 6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000, 6000, 2,  64, 2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',      16384, 6144, 2,   8, 6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',    24576, 6144, 2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32',  20000, 6000, 3,  32, 6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 60000, 5000, 2,  64, 6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2',  60000, 5000, 2,  32, 6.0, 'f16', False, False, 400),
    ('cells-ign-k16',        20000, 20000, 2, 16, 6.0, 'f32', True,  True,  400),
]


def injected(src):
    a1 = ('        if (RadiusCellRows2<DD,FP16>(a,u,0,(int)a.m,bin0,bin1,width,cuts,size0,size1)\n'
          '            && size0>0 && size1>0 && size0<=512 && size1<=512) {\n')
    assert src.count(a1) == 1, src.count(a1)
    src = src.replace(a1, (
        '        const bool r2ok_ = RadiusCellRows2<DD,FP16>(a,u,0,(int)a.m,bin0,bin1,width,cuts,size0,size1);\n'
        '        if (r2ok_ && size0>0 && size1>0 && size0<=512 && size1<=512) {\n'))
    a2 = '            dualDone = RadiusCellGroup2<DD,FP16>(a,u,0,0,size0,4096,size1);\n'
    assert src.count(a2) == 1
    src = src.replace(a2, a2 + (
        '            fprintf(stderr,"[R] r2=%d s0=%d s1=%d dual=%d\\n",(int)r2ok_,size0,size1,(int)dualDone);\n'))
    a3 = '    if (!dualDone) {\n        for (int t=0; t<nMy; ++t) {\n'
    assert src.count(a3) == 1
    src = src.replace(a3, (
        '    fprintf(stderr,"[T] nMy=%d dual=%d\\n",nMy,(int)dualDone);\n') + a3)
    a4 = '    if (used0 <= 0 || used1 <= 0) { return false; }\n'
    assert src.count(a4) == 1
    src = src.replace(a4, (
        '    fprintf(stderr,"[G] u0=%d u1=%d n0=%d n1=%d\\n",used0,used1,nq0,nq1);\n') + a4)
    return src


def build():
    src = io.open(os.path.join(PKG, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='').read()
    dbg = os.path.join(OUTD, 'k_dbg.cpp')
    io.open(dbg, 'w', encoding='utf-8', newline='\n').write(injected(src))
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim, 'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1', ab.SIM.extract_core(dbg), drv]
    tu = os.path.join(OUTD, '_tu_instr.cpp')
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_instr_%s.exe' % PKGNAME)
    import subprocess
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe


def grab(txt, tag):
    out = []
    for ln in txt.split('\n'):
        if ln.startswith(tag):
            out.append(dict(kv.split('=', 1) for kv in ln[len(tag):].split()))
    return out


def main():
    exe = build()
    print('== v1988 双格共享载入 · bn=%d 每核覆盖 ==' % BN)
    print('   %-22s %5s %5s %5s %8s %8s %s' % ('case', 'nMy2', 'dual', 'back', 'sum_nq', 'm', 'note'))
    allok = True
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        o = os.path.join(OUTD, '_instr_out.txt')
        rr, ee = ab.run(exe, c, o, BN)
        if rr is None:
            print('   %-22s 运行失败: %s' % (name, ee[:80]))
            allok = False
            continue
        T = grab(ee, '[T]')
        G = grab(ee, '[G]')
        R = grab(ee, '[R]')
        nmy2 = sum(1 for t in T if t['nMy'] == '2')
        dual = sum(1 for t in T if t['dual'] == '1')
        back = sum(1 for t in T if t['dual'] == '0')
        sum_nq = sum(int(g['n0']) + int(g['n1']) for g in G)
        mx = max([int(g['u0']) for g in G] + [int(g['u1']) for g in G]) if G else 0
        note = ''
        if sum_nq and sum_nq != m:
            note += 'SUM_NQ!=m '
            allok = False
        if dual and len([g for g in G]) != dual:
            note += 'G/T-mismatch '
        if dual < len(T):
            note += 'fallback'
        print('   %-22s %5d %5d %5d %8d %8d max_u=%d %s'
              % (name, nmy2, dual, back, sum_nq, m, mx, note))
    print('')
    print('RESULT: %s' % ('PASS' if allok else 'FAIL'))
    return 0 if allok else 1


sys.exit(main())
