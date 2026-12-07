# -*- coding: utf-8 -*-
"""bn=40 判题拓扑下的桶分布 A/B：v2236（8 点等宽切） vs v2254（64 点分位切）。

用法：python -B build\\v2254_bal4\\dbg40.py
每个包只跑第一个 smoke 用例（c6-k12-n8192-ru6，y != x）在 bn=40，注入 OFDBG 打印桶界 of[]。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run  # noqa: E402

CASES = run.SMOKE[:1]
PKGS = [('v2236-c6-newfam-fix', '_v54c36'), ('v2254-c6-bal4', '_v54c54')]


def main():
    for pkg, tag in PKGS:
        print('=' * 76)
        print('PKG %s  case %s  bn=40' % (pkg, CASES[0][0]))
        rc = run.run(pkg, tag, CASES, 'pass', force_c6=True, dbg_print=True, bns=(40,))
        print('rc=%d' % rc)
    return 0


if __name__ == '__main__':
    sys.exit(main())
