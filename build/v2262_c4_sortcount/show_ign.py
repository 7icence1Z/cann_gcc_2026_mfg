# -*- coding: utf-8 -*-
import importlib.util, os, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
spec = importlib.util.spec_from_file_location('run_suite', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
n1 = 0
for c in mod.CASES:
    ig = c[7]
    if ig:
        n1 += 1
    print('%-28s n=%-7d m=%-7d D=%d K=%-3d r=%-5s %-3s ignSame=%s' % (c[0], c[1], c[2], c[3], c[4], c[5], c[6], ig))
print('\n34 个用例里 ignSame=1 的：%d 个' % n1)
