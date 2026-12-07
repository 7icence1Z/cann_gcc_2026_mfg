# -*- coding: utf-8 -*-
"""一次性探针：把 `tot8192-over`（唯一一条 UB_OUT != 0 的用例）的 UBALIGN 明细打出来。
   UB_OUT 计的是**父包 fallback 路**（`RadiusGridScan` / `RadiusVecGateScan`，k=64）里的未对齐张量实参，
   不属于本包改的 `RadiusSmallDirect` —— 本文件只用来定位"是哪个 API"，不改任何既有文件。"""
import importlib.util
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('t4', os.path.join(HERE, 'test_us4.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

exe = m.compose(True, 'P')
cs = [c for c in m.CASES if c['name'] == 'tot8192-over'][0]
out = os.path.join(m.OUTD, '_probe_tot8192.txt')
raw, err = m.run_case(exe, cs['case'], out, cs['bn'])
print('rc-ok=%s  bytes=%s' % (raw is not None, len(raw) if raw else 0))
with io.open(os.path.join(HERE, '_probe_err.txt'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(err)
print('--- first 25 stderr lines ---')
for ln in err.split('\n')[:25]:
    print(repr(ln))
