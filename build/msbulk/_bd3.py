# -*- coding: utf-8 -*-
"""c4k 在 20/40/default 三个 blockDim 上的干净 A/B（A=bd592, B=v604ms，两臂同 host 带 RADIUS_RDIM）。"""
import sys
sys.path.insert(0, "build")
sys.path.insert(0, "build/_v549ab")
import ub  # noqa

R = ub.REM
parts = []
for tag, rdim in [("20", "20"), ("40", "40"), ("def", "")]:
    for arm, priv in [("A", "bd592"), ("B", "v604ms")]:
        env = ("RADIUS_RDIM=%s " % rdim) if rdim else ""
        parts.append('%sbash %s/ab2.sh run5 %s%s_c4k c4k %s 10 2>&1 '
                     '| grep -E "RUN rc|TIMING"' % (env, R, arm, tag, priv))
ub.sh(" ; ".join(parts), 2400)
ub.sh("cd %s && md5sum out_A20_c4k_c4k.bin out_B20_c4k_c4k.bin "
      "out_A40_c4k_c4k.bin out_B40_c4k_c4k.bin out_Adef_c4k_c4k.bin out_Bdef_c4k_c4k.bin" % R, 120)
