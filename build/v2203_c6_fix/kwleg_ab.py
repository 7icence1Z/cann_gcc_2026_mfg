# -*- coding: utf-8 -*-
# kwleg（父包本就准入的 kW 形状 k∈[9,31]）上，父包 vs 本包选中的布局 —— REPORT §5.1 的证据。
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('mdl', os.path.join(HERE, 'layout_model.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

print('kwleg A/B（父包 v2202 vs 本包 v2203 选中的布局）：')
for (k, mn, n) in [(9, 16384, 4096), (15, 32768, 8191), (17, 24576, 6144), (25, 65536, 4096)]:
    print('  k=%-2d m=%-6d n=%-5d  P: %-46s  N: %s'
          % (k, mn, n, m.tag(m.search(mn, k, n, False)), m.tag(m.search(mn, k, n, True))))
