# -*- coding: utf-8 -*-
"""临时查看器：打印冻结件里 PROBE_STUB / DRV 的正文（只读，不改任何冻结件）。"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
S40 = os.path.join(ROOT, 'build', 'v2041_csr_v3', 'test_csr40.py')
T = io.open(S40, encoding='utf-8', newline='').read()


def slice_r(text, marker):
    i = text.index(marker)
    cs = i + len(marker) + 1
    j = text.index("\n'''\n", cs)
    return text[cs:j + 1]


what = sys.argv[1] if len(sys.argv) > 1 else 'PROBE_STUB'
if what == 'PROBE_STUB':
    print(slice_r(T, "PROBE_STUB = r'''"))
elif what == 'DRV':
    body = slice_r(T, "DRV = r'''")
    print(body)
elif what == 'grep':
    pat = sys.argv[2]
    for i, line in enumerate(T.split('\n'), 1):
        if pat in line:
            print(i, line[:200])
