# -*- coding: utf-8 -*-
"""c6k32_suite：`_suite_vec.py` 的 29 用例，换成**有排序模型**的 shim 跑。

为什么不是直接跑 `_suite_vec.py`：它的 B 列（向量臂）用 `build/research/2dtile/shim2dt.h`，
而该头文件里**根本没有 `Sort32` / `MrgSort` / `MrgSortSrcList` 的声明** ⇒ 任何含排序原语的包
（含未改动的基线 v2335-us4-fma）B 列都编不过（已实测：同一条 `was not declared` 报在基线上）。
`build/` 既有脚本冻结不改，所以本脚本用 `build/v2202_suite/run_suite.py` 的 shim（**有** Sort32 模型）
重跑同一份 29 用例矩阵，判据两重：
  ① 与 golden 对拍（`RS.cmp_gold`）—— 语义正确；
  ② 与基线包**逐字节相同** —— 等价于 `_suite_vec.py` 的 A==B 差分口径。
用法：python -X utf8 -B build/c6k32_suite.py <新包名> [基线包名]
"""
import ast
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

C6OUT = os.path.join(ROOT, 'build', 'c6k32_out')   # 私有输出目录：_out 是多 agent 共享区，会被并发清掉
NEW = sys.argv[1] if len(sys.argv) > 1 else 'v2388-c6k32'
BASE = sys.argv[2] if len(sys.argv) > 2 else 'v2335-us4-fma'


def load_cases():
    src = io.open(os.path.join(ROOT, 'build', '_suite_vec.py'), encoding='utf-8').read()
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'CASES':
            return ast.literal_eval(node.value)
    raise SystemExit('读不到 _suite_vec.py 的 CASES')


def build(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in RS.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    parts = [
        '// auto (build/c6k32_suite.py)  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        RS.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1', RS.SHIMBASE, RS.SHIMTXT,
        'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1',
        core, RS.RUNTIME, drv + RS.DUMP,
    ]
    tag = '_c6s_' + pkg
    tu = os.path.join(C6OUT, '_tu%s.cpp' % tag)
    exe = os.path.join(C6OUT, '_%s.exe' % tag)
    os.makedirs(C6OUT, exist_ok=True)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe


def main():
    cases = load_cases()
    print('=' * 110)
    print('[c6k32_suite] %d 用例   NEW=%s   BASE=%s   （rs-shim 有排序模型，bn=1，RADIUS_HAVE_VEC=1）'
          % (len(cases), NEW, BASE))
    print('=' * 110)
    t0 = time.monotonic()
    exN, exB = build(NEW), build(BASE)
    print('  两个 TU 编译完成 %.1f s' % (time.monotonic() - t0))
    nbad, ngold, nzero = 0, 0, 0
    for (name, n, m, d, k, r, dt, ign, same, half) in cases:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oN = os.path.join(C6OUT, 'c6s.%s.%s.N.txt' % (NEW, name))
        oB = os.path.join(C6OUT, 'c6s.%s.%s.B.txt' % (BASE, name))
        rN, eN = ab.run(exN, c, oN, 1)
        rB, eB = ab.run(exB, c, oB, 1)
        if rN is None or rB is None:
            print('  %-24s 运行失败 N=%s B=%s' % (name, (eN or '')[-60:], (eB or '')[-60:]))
            nbad += 1
            continue
        okN, msgN, detN = RS.cmp_gold(rN, c)
        if not okN:
            ngold += 1
        same_bytes = (rN == rB)
        if not same_bytes:
            nbad += 1
            lim = min(len(rN), len(rB))
            p = next((t for t in range(lim) if rN[t] != rB[t]), lim)
            note = '首个差异 @ %d' % p
        else:
            note = '字节=%d' % len(rN)
        if all(v == 0 for v in rN[:8]) and len(rN) >= 8:
            nzero += 1
        print('  %-24s golden=%-5s NEW==BASE=%-5s  %s %s'
              % (name, 'OK' if okN else 'FAIL', same_bytes, note,
                 ('' if okN else '<%s>' % (msgN or '')[:30])))
    print('')
    print('RESULT: %s   （NEW!=BASE %d 例 / golden 不符 %d 例 / 共 %d 例）'
          % ('PASS' if (nbad == 0 and ngold == 0) else 'FAIL', nbad, ngold, len(cases)))
    return 0 if (nbad == 0 and ngold == 0) else 1


if __name__ == '__main__':
    sys.exit(main())
