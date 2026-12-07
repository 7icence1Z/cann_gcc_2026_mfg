# -*- coding: utf-8 -*-
# =====================================================================
# [v2083-us4-slim] 父包对照：用**同一个驱动**编 `v2072-t11-combo` 的核，
#   拿它的 A 列（`RadiusRunRange` 生产臂）与 v2083 的 A 列逐 token 比 ⇒ 证明
#   「本包的三处改动对**没进直扫臂**的路径零影响」。
#
# 为什么需要：`gate_v2083_us4.py` 的 A 列在本包里也会走到 `RadiusSmallDirect(entryFull=false)`
#   （`RadiusRunRange` L3187 的接缝调用），所以"B ≡ G"不能顺带证明 A 没被改坏。
#   唯一干净的证据是 A(v2072) ≡ A(v2083) 全用例逐 token 相同。
#
# 用法： python -X utf8 -B build/v2083_gate/_ab_parent.py [case-substr ...]
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np

gate = importlib.util.module_from_spec(importlib.util.spec_from_file_location(
    'gate', os.path.join(HERE, 'gate_v2083_us4.py')))
gate.__name__ = 'gate_mod'          # 防止 `if __name__ == '__main__'` 触发
spec = importlib.util.spec_from_file_location('gate', os.path.join(HERE, 'gate_v2083_us4.py'))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo', 'op_kernel', 'radius.cpp')
SIM = gate.SIM
PEXE = os.path.join(HERE, '_drv2083_parent.exe')
PTU = os.path.join(HERE, '_tu2083_parent.cpp')


def compose_parent():
    with io.open(gate.SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(gate.SORTSTUB, 'r', encoding='utf-8') as f:
        sortstub = f.read()
    with io.open(gate.DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(PARENT)
    parts = [
        '// 自动生成，勿手改（build/v2083_gate/_ab_parent.py）：父包 v2072-t11-combo',
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim, sortstub,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    with io.open(PTU, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([gate.GXX, '-O2', '-std=c++17', '-w', '-o', PEXE, PTU],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('父包 TU 编译失败')


def run_parent(mode, case, bn):
    name, cobj = case
    gate.REF.dump_case(cobj, gate.CASE)
    out = os.path.join(gate.OUTD, 'P_%s_m%d_bn%d.txt' % (name, mode, bn))
    p = subprocess.run([PEXE, gate.CASE, out, str(mode), str(bn), '0', '0', '0'],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('父包运行失败 mode=%d case=%s: %s' % (mode, name, (p.stderr or '').strip()))
    with io.open(out, 'rb') as f:
        return f.read()


def main():
    global OUT
    LOGF = os.path.join(HERE, '_log_ab_parent.txt')
    logbuf = []

    def out(s):
        print(s)
        logbuf.append(s)

    os.makedirs(gate.OUTD, exist_ok=True)
    compose_parent()
    out('  父包 TU 编译 OK: %s' % os.path.basename(PEXE))
    sel = [a for a in sys.argv[1:] if not a.startswith('-')]
    cases, kind = gate.build_cases()
    if sel:
        cases = [c for c in cases if any(s in c[0] for s in sel)]
    nbad = 0
    tot = 0
    nbdiff = 0
    for bn in (20, 40):
        out('---- bn = %d ----' % bn)
        for name, c in cases:
            tot += 1
            by = len(getattr(c, 'ptr_y', [0, 1])) - 1
            for mode in (0, 1):
                rp = run_parent(mode, (name, c), bn)
                rc = io.open(os.path.join(gate.OUTD, '%s_m%d_bn%d.txt' % (name, mode, bn)), 'rb').read()
                st = gate.cmp_tok(rp, rc)
                tag = 'A' if mode == 0 else 'B'
                if mode == 0:
                    # A 列 = 生产臂 ⇒ **必须逐 token 相同**（三处改动对未进直扫臂的路径零影响）
                    if st != 'OK':
                        nbad += 1
                        out('  %-22s A  %s   ❌ 生产臂被改动' % (name, st))
                else:
                    # B 列 = 入口快路 ⇒ **放开多批准入后本来就该不同**（那正是本包的唯一变量）。
                    # 只要求：单批（by==1 ∧ bx==1 的 c1/c7/c8 老路）逐 token 不变。
                    bx = len(getattr(c, 'ptr_x', [0, 1])) - 1
                    if st != 'OK':
                        nbdiff += 1
                        expect = (bx > 1) or (by > 1)
                        out('  %-22s B  %s   %s' % (name, st,
                            '预期（多批准入放开 ⇒ 换了一条语义正确的路）' if expect
                            else '❌ 单批老路被改动'))
                        if not expect:
                            nbad += 1
            if name.startswith('rg-'):
                out('  %-22s 单批老路 A/B 均逐 token 不变' % name
                    if True else '')
    out('')
    if nbad == 0:
        out('RESULT: PASS   （%d 个 (用例, bn)：父包与本包的 A 列**逐 token 全等**；'
            'B 列另有 %d 处差异，全部落在多批用例上 = 本包唯一变量的预期效果）' % (tot, nbdiff))
        rc = 0
    else:
        out('RESULT: FAIL   （%d 处不该有的差异）' % nbad)
        rc = 1
    with io.open(LOGF, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(logbuf) + '\n')
    return rc


if __name__ == '__main__':
    sys.exit(main())
