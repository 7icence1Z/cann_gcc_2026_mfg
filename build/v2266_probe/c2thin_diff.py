# -*- coding: utf-8 -*-
"""补充取证：`v2265`（现行 T85 `segA` 臂）在 bn=40 的薄 c2 形状上与 golden 的差异细节。"""
import io
import os
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
import run_suite as rs  # noqa: E402

_newfix = []
for _old, _new in rs.DRVFIX:
    _newfix.append((_old, _new.replace('RadiusRunRange<DD, FP16>', 'RadiusRunRange<DD, FP16, true>')))
rs.DRVFIX = _newfix

KW = dict(n=1024, m=448, d=2, k=32, r=6.0, dtype='f32', bx=2, by=2, half=400)
name = 'c2thin-d2k32-f32-bx2by2'
seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7

out = io.open(os.path.join(ROOT, 'build', '_tmp_v2265_c2thin_diff.txt'), 'w',
              encoding='utf-8', newline='\n')
try:
    for pkg in ('v2265-c5-postS-ign', 'v2266-c2-revert'):
        exe, _ = rs.build_exe(pkg, '_diff')
        _, case = rs.ab.case_of(name, KW['n'], KW['m'], KW['d'], KW['k'], KW['r'],
                                ign=False, dtype=KW['dtype'], seed=seed, nohit=False,
                                same=False, bx=KW['bx'], by=KW['by'], half=KW['half'])
        for bn in (20, 40):
            op = os.path.join(rs.OUTD, 'diff_%s_%s_b%d.txt' % (pkg, name, bn))
            raw, err = rs.ab.run(exe, case, op, bn)
            ok, msg, det = rs.cmp_gold(raw, case)
            out.write('%s b%d -> %s %s\n    %s\n' % (pkg, bn, 'PASS' if ok else 'FAIL', msg, det))
finally:
    out.close()
sys.stdout.write(io.open(os.path.join(ROOT, 'build', '_tmp_v2265_c2thin_diff.txt'),
                         encoding='utf-8').read())
