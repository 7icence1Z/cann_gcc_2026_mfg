# -*- coding: utf-8 -*-
"""只生成差异根因探针用例（不动 F1..F10）。

用法： python -X utf8 -B build\\v572_verify\\mkfx_probe.py G1 G2 ...
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mkfx

PROBE = {
    # 与 F1 同形，只把 K 从 8 抬到 32（测「K=8 是不是触发器」）
    "G1": dict(m=75,  K=32, n=1024, D=3, bx=1, by=1, dt="fp32", fill=0.12125, ign=0),
    # 与 F1 同形，只把 dtype 换成 fp16（测「fp32 是不是触发器」）
    "G2": dict(m=75,  K=8,  n=1024, D=3, bx=1, by=1, dt="fp16", fill=0.12125, ign=0),
    # 与 F1 同形，只把 D 换成 2（测「D=3 是不是触发器」）
    "G3": dict(m=75,  K=8,  n=1024, D=2, bx=1, by=1, dt="fp32", fill=0.12125, ign=0),
    # 64 的倍数性：n=1024 已过，n=1088（64 的倍数但比 kSg 大? 不，1088>1024 ⇒ 两个 chunk）
    "G4": dict(m=75,  K=8,  n=1088, D=3, bx=1, by=1, dt="fp32", fill=0.12125, ign=0),
    # n=1040 = 16×65，不是 64 的倍数但 >1024
    "G5": dict(m=75,  K=8,  n=1040, D=3, bx=1, by=1, dt="fp32", fill=0.12125, ign=0),
}


def main(argv):
    names = argv or list(PROBE)
    mkfx.OUT.mkdir(parents=True, exist_ok=True)
    for nm in names:
        mkfx.build(nm, PROBE[nm])
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
