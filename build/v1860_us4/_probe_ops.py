# -*- coding: utf-8 -*-
"""一次性探针：打印两条极端用例的 UB 对齐分母 `UB_OPS` / 违规数，用于 NOTES 里"陷阱真的跑了"的实数。
   只读 `test_us4.py`（importlib 导入，不改它、不改任何既有文件），只跑 2 条用例。"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('t4', os.path.join(HERE, 'test_us4.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

exe = m.compose(True, 'Q')
for name in ('nq128-cap', 'ign-same-multi-dense', 'tot8192-over', 'c1like-f32-d3'):
    cs = [c for c in m.CASES if c['name'] == name][0]
    out = os.path.join(m.OUTD, '_probe_%s.txt' % name)
    raw, err = m.run_case(exe, cs['case'], out, cs['bn'])
    tb = m.trace(err)
    print('%-22s UB_OPS=%-7d UB_BAD=%-5d UB_IN=%-4d UB_AUX=%-5d SD_NQ=%-5d FALLBACK=%d'
          % (name, tb['UB_OPS'], tb['UB_BAD'], tb['UB_IN'], tb['UB_AUX'], tb['SD_NQ'], tb['FALLBACK']))
