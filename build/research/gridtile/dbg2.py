# -*- coding: utf-8 -*-
# [gridtile] 带仪表的单例调试：把 v332 的 core 文本打两处 fprintf 补丁后单独编译，
# 用来定位"某查询窗口里一个候选都没有"到底是格号算错还是建表算错。
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ab  # noqa: E402

name = sys.argv[1] if len(sys.argv) > 1 else 'd2-n2048-k4'
bn = int(sys.argv[2]) if len(sys.argv) > 2 else 1
qblk = int(sys.argv[3]) if len(sys.argv) > 3 else 0
cases = dict(ab.case_list())
case = cases[name]
casepath = os.path.join(HERE, '_dbg2_case.txt')
ab.REF.dump_case(case, casepath)

core = ab.SIM.extract_core(ab.PKGS['v332'][0])

P1 = '                int64_t cc[GRID_CELMAX];'
assert core.count(P1) == 1, core.count(P1)
D1 = ('                if (a.ignSame || true) { fprintf(stderr, "Q i=%d qx=%d qy=%d qz=%d nbase=%d\\\\n",'
      ' (int)i, (int)qx, (int)qy, (int)qz, (int)nbase); }\n')
core = core.replace(P1, D1 + P1)

P2 = '            cst.SetValue((uint32_t)NC, acc);'
assert core.count(P2) == 1, core.count(P2)
D2 = ('            { int nnz = 0; int first = -1; for (int c = 0; c < (int)NC; ++c) {'
      ' int d = (int)cst.GetValue((uint32_t)c + 1) - (int)cst.GetValue((uint32_t)c);'
      ' if (d) { ++nnz; if (first < 0) { first = c; } } }'
      ' fprintf(stderr, "B nbase=%d valid=%d anc=(%f,%f) invs=%f nnz=%d first=%d'
      ' c0=%.6f c1=%.6f v0=%.6f v6=%.6f\\\\n", (int)nbase, (int)valid, (double)anc0,'
      ' (double)anc1, (double)invs, nnz, first, (double)c0.GetValue(0), (double)c1.GetValue(0),'
      ' (double)c0.GetValue(6), (double)c1.GetValue(6)); }\n')
core = core.replace(P2, D2 + P2)

exe = ab.compose(core, True, 'dbg2_v332')
o = os.path.join(HERE, '_dbg2_out.txt')
p = subprocess.run([exe, casepath, o, '0', str(bn), str(qblk), '0', '0'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print('rc=%d' % p.returncode)
print(p.stderr or '')
