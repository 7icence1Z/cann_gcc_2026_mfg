# -*- coding: utf-8 -*-
"""一次性探针 2：把新臂里每一处 `return false;` 换成带编号的 fprintf（**只在本地 TU 里**，
提交用内核一个字节都不改），跑一次即可知道它从哪一道闸退出、或是否走完。

用法： python -X utf8 -B build/v1960_c6cells/probe2.py [k] [n] [m] [r] [half]
"""
import importlib.util
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v1960-c6-cells', 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_out')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

_spec = importlib.util.spec_from_file_location(
    'ab2dt', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_p2_%d.txt' % os.getpid())

args = [a for a in sys.argv[1:] if not a.startswith('-')]
K = int(args[0]) if args else 10
N = int(args[1]) if len(args) > 1 else 4096
M = int(args[2]) if len(args) > 2 else 12288
R = float(args[3]) if len(args) > 3 else 0.5
HALF = int(args[4]) if len(args) > 4 else 40
BN = int(args[5]) if len(args) > 5 else 1


def main():
    core = ab.SIM.extract_core(KERNEL)
    a = core.index('bool RadiusQueryCellsLocal(')
    b = core.index('//#@SPLIT@#//') if '//#@SPLIT@#//' in core else -1
    # 函数体：从定义到 "// ---- 调用点" 之前（用调用行定位）
    b = core.index('RadiusQueryCellsLocal<DD, FP16>(a, qs0')
    body = core[a:b]
    sites = [m.start() for m in re.finditer(r'return false;', body)]
    print('新臂内 return false 站点数：%d' % len(sites))
    out = []
    prev = 0
    for i, pos in enumerate(sites):
        out.append(body[prev:pos])
        out.append('{ fprintf(stderr, "DEC%02d\\n"); return false; } ' % i)
        prev = pos + len('return false;')
    out.append(body[prev:])
    newbody = ''.join(out)
    # 原地的 "return false;" 前面往往已经有 "{ " ⇒ 会产生 "if (...) {  { fprintf... return false; } }" 合法
    newbody = newbody.replace('{  {', '{ {').replace('} }', '} }')
    core2 = core[:a] + newbody + core[b:]
    # 走完的标记
    tail = '        PipeBarrier<PIPE_ALL>();\n        return true;'
    assert core2.count(tail) == 1
    core2 = core2.replace(tail, '        fprintf(stderr, "DEC99 done\\n");\n' + tail, 1)

    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core2, drv]
    tu = os.path.join(OUTD, '_tu_p2.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_p2.exe')
    p = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile fail')

    name = 'p2-k%d-n%d-m%d' % (K, N, M)
    _nm, case = ab.case_of(name, N, M, 2, K, R, dtype='f32', seed=7, half=HALF)
    raw, err = ab.run(exe, case, os.path.join(OUTD, '_p2_out.txt'), BN)
    decs = [l for l in err.split('\n') if l.startswith('DEC')]
    from collections import Counter
    print('bn=%d  DEC 事件：%s' % (BN, dict(Counter(decs))))
    print('STAT: %s' % ab.parse_stat(err))


sys.exit(main())
