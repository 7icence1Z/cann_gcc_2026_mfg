# -*- coding: utf-8 -*-
#   [v2552-c6qtile 自证驱动] 复刻 `build/v2202_suite/run_suite.py` 的整套对拍，
#   只把 `CASES` 换成 **c6 形状族**（n=1960/2048、k 非 8 倍数 ⇒ `RadiusUbDirect` 的 wideB 写回攒批臂）。
#   本脚本**不改** build/ 下任何既有文件；只 import 后覆盖模块级 CASES。
import importlib.util
import os
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
SUITE = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')


def load_suite():
    spec = importlib.util.spec_from_file_location('v2202_rs_c6b', SUITE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main(argv):
    pkg = argv[1] if len(argv) > 1 else 'v2552-c6qtile'
    m = load_suite()
    # 末例是 CSR 臂（让 run_suite 的“Sort32 活性”判据成立，RESULT 才有意义）
    m.CASES = [
        # name                     n     m    d  k    r   dtype ign same half bx by  bns
        ('c6r-n1960-k12-m512',   1960,   512, 2, 12, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('c6r-n1960-k12-m5000',  1960,  5000, 2, 12, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('c6r-n1960-k12-m15232', 1960, 15232, 2, 12, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('c6r-n1960-k5-m2000',   1960,  2000, 2,  5, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('c6r-n1960-k10-m2000',  1960,  2000, 2, 10, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('c6r-n2048-k31-m3000',  2048,  3000, 2, 31, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
        ('csr-k32-d2-f32',       4096,   512, 2, 32, 6.0, 'f32', 0, False, 400, 1, 1, (40,)),
    ]
    return m.main(['run_c6b.py', pkg])


if __name__ == '__main__':
    sys.exit(main(sys.argv))
