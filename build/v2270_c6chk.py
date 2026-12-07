# -*- coding: utf-8 -*-
"""v2270 bn=40 专项（判题拓扑）：kW 形状用套件同尺度 m=4320（m=20480 会撞臂的容量枚举 ⇒ 臂自己拒绝），
另加 k16/k24（!kW 对照）与 c4/c5 两条防回归。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join('build', 'v2260_merge'))
import v2270_c6run as run  # noqa: E402

CASES = [
    ('c6-k12-n8192-m4320', 8192, 4320, 2, 12, 6.000, 'f32', 0, 400, 0),
    ('c6-k15-n8192-m4320', 8192, 4320, 2, 15, 6.000, 'f32', 0, 400, 0),
    ('c6-k17-n8192-m4320', 8192, 4320, 2, 17, 6.000, 'f32', 0, 400, 0),
    ('c6-k23-n8192-m4320', 8192, 4320, 2, 23, 6.000, 'f32', 0, 400, 0),
    ('c6-k16-n8192-m4320', 8192, 4320, 2, 16, 6.000, 'f32', 0, 400, 0),
    ('c6-k24-n8192-m4320', 8192, 4320, 2, 24, 6.000, 'f32', 0, 400, 0),
]


def main():
    pkg = sys.argv[1] if len(sys.argv) > 1 else 'v2270-c6-batch'
    rc = run.run(pkg, '_v2270', CASES, 'pass', force_c6=True, bns=(40,))
    print('rc=%d' % rc)
    return rc


if __name__ == '__main__':
    sys.exit(main())
