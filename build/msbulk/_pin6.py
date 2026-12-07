# -*- coding: utf-8 -*-
"""c6 形状钉死 + A/B（官方 c6 = 814.849 µs @20 块，fp32 D=2 K=32）。"""
import sys
sys.path.insert(0, "build")
sys.path.insert(0, "build/_v549ab")
import ub  # noqa

R = ub.REM
GEN = "/workspace/dsh/wr/ab_ubdeep/msp/gen_msp.py"
ub.sh("cd %s && python3 %s fx_c6j 7400 32 2048 2 0.09 fp32" % (R, GEN), 900)
parts = []
for arm, priv in [("A", "bd592"), ("B", "v604ms20")]:
    parts.append('RADIUS_RDIM=20 bash %s/ab2.sh run5 %s20_c6j c6j %s 10 2>&1 '
                 '| grep -E "RUN rc|TIMING"' % (R, arm, priv))
ub.sh(" ; ".join(parts), 1800)
ub.sh("cd %s && md5sum out_A20_c6j_c6j.bin out_B20_c6j_c6j.bin" % R, 120)
