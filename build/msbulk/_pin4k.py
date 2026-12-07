# -*- coding: utf-8 -*-
"""c4 形状再逼近：按 T@20(m) ≈ 30 + 0.2634·m 反解 m≈9800，取 10000。"""
import sys
sys.path.insert(0, "build")
sys.path.insert(0, "build/_v549ab")
import ub  # noqa

R = ub.REM
GEN = "/workspace/dsh/wr/ab_ubdeep/msp/gen_msp.py"
ub.sh("cd %s && python3 %s fx_c4k 10000 64 16384 2 0.04 fp32" % (R, GEN), 900)
parts = []
for arm, priv in [("A", "bd592"), ("B", "v604ms20")]:
    parts.append('RADIUS_RDIM=20 bash %s/ab2.sh run5 %s20_c4k c4k %s 10 2>&1 '
                 '| grep -E "RUN rc|TIMING"' % (R, arm, priv))
ub.sh(" ; ".join(parts), 1800)
names = []
for fx in ["c4j", "c5j", "c4k"]:
    for arm in ["A20", "B20"]:
        names.append("out_%s_%s_%s.bin" % (arm, fx, fx))
ub.sh("cd %s && md5sum " % R + " ".join(names), 120)
