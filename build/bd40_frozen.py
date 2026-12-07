# -*- coding: utf-8 -*-
"""确认冻结基线 v940-c2vec 一个字节都没动（复制源只读）。"""
import hashlib
import pathlib
import sys

sys.stdout.reconfigure(encoding='utf-8')
EXP = {
    'NOTES.md': ('ABED69C677A10FD6AEC0D6F9B8B18A17', 9010),
    'op_host/radius.cpp': ('0EF3BB2B99F536484B11AAAA63611DA5', 12394),
    'op_kernel/radius.cpp': ('3FDCDA816CE866E4E122719D2524F237', 134063),
    'op_kernel/radius_tiling.h': ('1036A15004028CF2B3069319C56A7618', 1562),
    'op_kernel/tiling_key_radius.h': ('617ECDA0A215F355F7493123EB2FEFC3', 322),
}
base = pathlib.Path(r'D:\cann_gcc_2026_mfg\ops\radius\v940-c2vec')
bad = 0
for rel, (md5, size) in EXP.items():
    b = (base / rel).read_bytes()
    got = hashlib.md5(b).hexdigest().upper()
    ok = (got == md5 and len(b) == size)
    bad += 0 if ok else 1
    print('%-40s %s  %7d B  %s' % (rel, got, len(b), 'OK' if ok else '*** CHANGED ***'))
print('RESULT:', 'FROZEN OK' if bad == 0 else 'BASELINE TOUCHED')
