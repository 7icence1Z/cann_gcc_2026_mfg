# -*- coding: utf-8 -*-
"""Diff v269-verdict against v247-onecore (the last TP1-green single-writer package)."""
import difflib
import io
import os

PAIRS = [('op_kernel/radius.cpp', 0),
         ('op_host/radius.cpp', 0)]

for rel, _ in PAIRS:
    a = os.path.join('ops', 'radius', 'v247-onecore', rel)
    b = os.path.join('ops', 'radius', 'v269-verdict', rel)
    ta = io.open(a, encoding='utf-8', newline='').read().split('\n')
    tb = io.open(b, encoding='utf-8', newline='').read().split('\n')
    print('=' * 90)
    print('%s   v247: %d lines / %d B    v269: %d lines / %d B' %
          (rel, len(ta), os.path.getsize(a), len(tb), os.path.getsize(b)))
    print('=' * 90)
    out = list(difflib.unified_diff(ta, tb, 'v247/' + rel, 'v269/' + rel, lineterm='', n=2))
    for line in out:
        print(line)
    print()
