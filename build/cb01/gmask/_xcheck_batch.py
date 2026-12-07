# -*- coding: utf-8 -*-
"""跨批语义旁证：v940 的 seg 臂（`RadiusRunSegVecF32`）在**稠密命中**的多批 fixture 上，
   与同一文件的标量链是否仍然逐字节相等。

动机：`J2`（`r=6.0, n=448, d=2`）的期望命中 = π·36·448/640000 ≈ **0.08/查询** ⇒ 20 条查询总共
约 1~2 个命中，跨批差异几乎不可能显形 ⇒ `A==B True` 对"跨批配对"没有诊断力。
本脚本把 `r` 拉到 21（期望 ≈ 12 命中/查询、且 3/4 是非本批点）再看一次。

用法：python -B build\\cb01\\gmask\\_xcheck_batch.py
只读交付包，只写 build/cb01/gmask/pkg/。
"""
import importlib.util
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location('ri', os.path.join(HERE, '_run_inst.py'))
ri = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ri)

CASES = [
    # name, n, m, d, k, r, dtype, bx, by, half
    ('X1-dense-b4-r21',  448, 20, 2, 32, 21.0, 'f32', 4, 4, 400),
    ('X2-dense-b4-r40',  448, 20, 2, 32, 40.0, 'f32', 4, 4, 400),
    ('X3-dense-b2-r40',  448, 20, 2, 32, 40.0, 'f32', 2, 2, 400),
    ('X4-dense-b4-k8',   448, 20, 2, 8,  40.0, 'f32', 4, 4, 400),
    ('X5-sparse-b4-ref', 448, 20, 2, 32, 6.0,  'f32', 4, 4, 400),
]


def main():
    exV = ri.compose(True, 'xbV', iter_kern=None) if False else ri.compose(True, 'xbV')
    exS = ri.compose(False, 'xbS')
    rows = []
    for (nm, n, m, d, k, r, dt, bx, by, half) in CASES:
        c = ri.ab.case_of(nm, n, m, d, k, r, dtype=dt, seed=700, bx=bx, by=by, half=half)[1]
        oV = os.path.join(ri.OUTD, '_xb_%s_V.txt' % nm)
        oS = os.path.join(ri.OUTD, '_xb_%s_S.txt' % nm)
        rV, eV = ri.ab.run(exV, c, oV, bn=40)
        rS, eS = ri.ab.run(exS, c, oS, bn=40)
        same = 'CRASH' if (rV is None or rS is None) else (rV == rS)
        inst = ri.parse(eV)[0] or {}
        blks = ri.parse(eV)[3]
        nv = [int(x['nvu']) for x in blks]
        rows.append((nm, same, len(blks), sum(nv), inst.get('gath', '?')))
        print('%-18s A==B=%-5s blk=%3d Σnvu=%5d Gather=%s' % (nm, same, len(blks), sum(nv), inst.get('gath', '?')))
    bad = sum(1 for x in rows if x[1] is not True)
    print('')
    print('RESULT: %s  (不等 %d / %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(rows)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
