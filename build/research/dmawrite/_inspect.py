# -*- coding: utf-8 -*-
"""一次性巡检：hostsim 的 DRIVER / 相关符号调用点。"""
import sys
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
p = ROOT / 'tools' / 'radius_hostsim.py'
s = p.read_text(encoding='utf-8', errors='replace').split('\n')
print('hostsim lines:', len(s))
keys = ('DRIVER', 'RadiusRunRange', 'RadiusPut', 'RadiusScanQuery', 'RadiusScanBlock',
        'RadiusRunSegs', 'qblk', 'RadiusRunRangeBlocked', 'RadiusCoreArgs')
for i, l in enumerate(s, 1):
    if any(k in l for k in keys):
        print(i, l)
