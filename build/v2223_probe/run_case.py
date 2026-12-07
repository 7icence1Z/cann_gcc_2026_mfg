# -*- coding: utf-8 -*-
"""用**判题拓扑形状**跑临时探针包：`bn=40` + `m` 逐级放大到判题量级（c4 的 m≈25600）。

做法：import 冻结门禁 `build/v2202_suite/run_suite.py`（**只读**），把它的模块级 `CASES`
在本进程里替换成本包自带的用例（不落盘、不改冻结文件），再调它的 `main()`。
⇒ 编出来的是同一个 TU、同一套 shim、同一套 golden 对拍，只是用例换了。

用法: python -B build/v2223_probe/run_case.py v2223-probe-tmp [--keep]
"""
import importlib.util
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
LOG = os.path.join(ROOT, 'build', 'v2223_probe', '_probe.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# 判题同形用例：c4 的 n ∈ [16384,24576)、m 未测（本仓判题基准 415 µs 反推 m 量级）；
#   c5 的 n ∈ [57344,65536)、m ≈ 5.1e3（v438-pchunk 实测）。
CASES = [
    # name                        n        m      d  k   r     dtype ign same hf bx by  bns
    ('jd-c4-n16k-m512',        16385,    512,   2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('jd-c4-n16k-m5120',       16385,   5120,   2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('jd-c4-n16k-m25600',      16385,  25600,   2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ('jd-c5-n57k-m5120',       57344,   5120,   3, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
]


def load_suite():
    spec = importlib.util.spec_from_file_location('v2202_suite_mod', SUITE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)      # 只 import，不跑 main
    return mod


def main(argv):
    pkg = argv[1] if len(argv) > 1 else 'v2223-probe-tmp'
    pick = [a for a in argv[2:] if not a.startswith('-')]
    mod = load_suite()
    cases = CASES if not pick else [c for c in CASES if any(p in c[0] for p in pick)]
    mod.CASES[:] = cases
    if os.path.exists(LOG):
        os.remove(LOG)
    print('[v2223_probe] 用例 %d 条（判题拓扑 bn=40）' % len(cases))
    for c in cases:
        print('   %-22s n=%-6d m=%-6d d=%d k=%d %s' % (c[0], c[1], c[2], c[3], c[4], c[6]))
    rc = mod.main(['run_suite.py', pkg] + [a for a in argv[2:] if a.startswith('-')])
    print('\n[v2223_probe] 探针日志: %s' % LOG)
    if os.path.exists(LOG):
        for line in io.open(LOG, encoding='utf-8', newline=''):
            print('   ' + line.rstrip())
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv))
