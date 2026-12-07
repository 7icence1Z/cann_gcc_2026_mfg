# -*- coding: utf-8 -*-
"""借 v2108 的 A/B 40 线程真同步驱动程序（已被 48 例跑绿），只换**被测内核**，
把 v2116 基线的 c4 CSR 路径在判题拓扑（bn=40）下跑一遍，打 PROBE 分布 + A/B 逐字节。

用法: python -B build/v2117_probe2.py <pkg> [case_filter ...]
"""
import importlib.util
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
CHILD = os.path.join(ROOT, 'build', 'v2108_verify', '_run_v2108_child.py')

spec = importlib.util.spec_from_file_location('ch', CHILD)
ch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ch)

pkg = sys.argv[1] if len(sys.argv) > 1 else 'v2116-t29-combo'
ch.PKG = pkg
ch.KERNEL = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
ch.OUTD = os.path.join(ROOT, 'build', 'v2117_probe_out', '_ab40')
os.makedirs(ch.OUTD, exist_ok=True)

# name, n, m, d, k, r, f16, ign, same, hot, hit, Gs, Cp, part    (Gs/Cp/part 只打印，不做判据)
CASES = [
    ('c4-k64',        20480, 22272, 2, 64, 0.1260, 0, 0, 0, 0, 1, 0, 0, 0),
    ('c4-sparse-r01', 16384, 16384, 2, 64, 0.1000, 0, 0, 0, 0, 1, 0, 0, 0),
    ('c4-dense-r20',  20480,  8192, 2, 64, 2.0000, 0, 0, 0, 0, 1, 0, 0, 0),
    ('c4-same-ign',   16384, 16384, 2, 64, 0.1500, 0, 1, 1, 0, 1, 0, 0, 0),
    ('c4-k32',        16384,  8192, 2, 32, 0.1260, 0, 0, 0, 0, 1, 0, 0, 0),
    ('c4-hot',        16384,  8192, 2, 64, 0.1500, 0, 0, 0, 1, 1, 0, 0, 0),
    ('c4-m81920',     20480, 81920, 2, 64, 0.1500, 0, 0, 0, 0, 1, 0, 0, 0),
]
ch.CASES = CASES
if len(sys.argv) > 2:
    ch.CASES = [c for c in CASES if any(s in c[0] for s in sys.argv[2:])]
sys.exit(ch.main())
