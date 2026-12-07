# -*- coding: utf-8 -*-
"""20 块 A/B 补齐 + 全部 OUTBIN 哈希汇总。"""
import sys
sys.path.insert(0, "build")
sys.path.insert(0, "build/_v549ab")
import ub  # noqa

R = ub.REM
parts = []
for fx in ["c5like", "c6ms"]:
    for arm, priv in [("A", "bd592"), ("B", "v604ms20")]:
        parts.append(
            'RADIUS_RDIM=20 bash %s/ab2.sh run5 %s20_%s %s %s 10 2>&1 | grep -E "RUN rc|TIMING"'
            % (R, arm, fx, fx, priv))
ub.sh(" ; ".join(parts), 1200)

names = []
for fx in ["c4ms", "c5like", "c6ms", "c4sh", "c4x4", "d2n2048", "c2n4096"]:
    for arm in ["A", "B", "AS"]:
        names.append("out_%s_%s_%s.bin" % (arm, fx, fx))
ub.sh("cd %s && md5sum " % R + " ".join(names), 180)
