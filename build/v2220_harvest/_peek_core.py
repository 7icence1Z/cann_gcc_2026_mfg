# -*- coding: utf-8 -*-
import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'research', '2dtile'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
import ab2dt as ab  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
for pkg in ('v2220-probe-tmp',):
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    core = ab.SIM.extract_core(p)
    print('原始 %d B -> core %d B' % (os.path.getsize(p), len(core.encode('utf-8'))))
    print('--- core 头 800 字符 ---')
    print(core[:800])
    print('--- 是否含 PROBE:', 'v2220 PROBE' in core)
    src = io.open(p, encoding='utf-8', newline='').read()
    print('--- 源文件头 300 ---')
    print(src[:300])
