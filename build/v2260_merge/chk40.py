# -*- coding: utf-8 -*-
"""v2260 的 bn=40 判题拓扑校验：c6 必须 40/40 核进 RadiusC6XWin，且 PASS。

用法：python -B build\\v2260_merge\\chk40.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run  # noqa: E402


def main():
    pkg = 'v2260-c5c6-combo'
    rc = run.run(pkg, '_v60b40', run.SMOKE[:1], 'pass', force_c6=True, bns=(40,))
    print('rc=%d' % rc)
    return rc


if __name__ == '__main__':
    sys.exit(main())
