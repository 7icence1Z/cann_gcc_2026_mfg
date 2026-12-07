# -*- coding: utf-8 -*-
"""按基线 µs 反查钉死 c4/c5 的 ms 形状，再在钉死的形状上做 20 块 A/B。

判据：反查形状的 A 臂（bd592, 20 块）median 必须落在官方基线 2620 / 1024 的 ±5% 内，
否则该"重建"作废（AGENTS：重建形状必须用基线 µs 反查钉死才算证据）。
"""
import sys
sys.path.insert(0, "build")
sys.path.insert(0, "build/_v549ab")
import ub  # noqa

R = ub.REM
GEN = "/workspace/dsh/wr/ab_ubdeep/msp/gen_msp.py"

# c4: fp32 D=2 K=64 n=16384（与 fx_c4ms 同 n），按 T@20(m) 拟合 m ≈ 14336
ub.sh("cd %s && python3 %s fx_c4j 14336 64 16384 2 0.04 fp32" % (R, GEN), 900)
# c5: fp16 D=3 K=64 n=16384，m ≈ 3072
ub.sh("cd %s && python3 %s fx_c5j 3072 64 16384 3 0.0977 fp16" % (R, GEN), 900)

parts = []
for fx in ["c4j", "c5j"]:
    for arm, priv in [("A", "bd592"), ("B", "v604ms20")]:
        parts.append('RADIUS_RDIM=20 bash %s/ab2.sh run5 %s20_%s %s %s 10 2>&1 '
                     '| grep -E "RUN rc|TIMING"' % (R, arm, fx, fx, priv))
ub.sh(" ; ".join(parts), 1800)
ub.sh("cd %s && md5sum out_A_c4j_c4j.bin out_B_c4j_c4j.bin "
      "out_A_c5j_c5j.bin out_B_c5j_c5j.bin" % R, 120)
