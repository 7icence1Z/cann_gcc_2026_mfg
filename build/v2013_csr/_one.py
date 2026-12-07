# -*- coding: utf-8 -*-
"""单用例跑一次（定位稠密档挂死用）：_one.py n m d k r f16 ign same [which]"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.stdout.reconfigure(encoding='utf-8')
import glob
import importlib.util
_spec = importlib.util.spec_from_file_location('t40', os.path.join(HERE, 'test_csr40.py'))
_t40 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_t40)
a = sys.argv[1:]
n, m, d, k, r, f16, ign, same = a[:8]
which = a[8] if len(a) > 8 else 'AB'
for tag in ('A', 'B'):
    if tag not in which:
        continue
    exe = _t40.compose(tag == 'B', tag)   # 先重编（保证跑的是当前内核）
    out = os.path.join(HERE, '_csr40', '_one_%s.bin' % tag)
    try:
        p = subprocess.run([exe, out, n, m, d, k, r, f16, ign, same, '0'],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=60)
        print(tag, 'rc=%d' % p.returncode, (p.stdout or '').strip())
        if p.stderr:
            print('   ERR', p.stderr.strip())
    except subprocess.TimeoutExpired:
        print(tag, 'TIMEOUT 60s  <== 挂在这里')
