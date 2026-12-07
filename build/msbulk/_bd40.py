# -*- coding: utf-8 -*-
"""c4k 在 40 块与 48 块的 A/B（判题同款 20 块已有读数；这里补另两个 blockDim）。"""
import sys
sys.path.insert(0, "build")
sys.path.insert(0, "build/_v549ab")
import ub  # noqa

R = ub.REM
parts = []
for rdim in ["40", "48"]:
    for arm, priv in [("A", "bd592"), ("B", "v604ms20")]:
        parts.append('RADIUS_RDIM=%s bash %s/ab2.sh run5 %s_%s_c4k c4k %s 10 2>&1 '
                     '| grep -E "RUN rc|TIMING"' % (rdim, R, arm, rdim, priv))
ub.sh(" ; ".join(parts), 1800)
ub.sh("cd %s && md5sum out_A_40_c4k_c4k.bin out_B_40_c4k_c4k.bin "
      "out_A_48_c4k_c4k.bin out_B_48_c4k_c4k.bin" % R, 120)
# dir 阶段其余形状的读数
ub.sh("grep -B2 -E 'TIMING' %s/logs_ms/abdir.log | grep -A2 -E 'd2n2048|c2n4096' | head -30" % R, 120)
