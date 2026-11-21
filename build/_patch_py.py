# -*- coding: utf-8 -*-
"""Make entry_arms.sh pick its python interpreter ($PY) instead of hardcoding python3.

Why: on Windows/git-bash python3 is the Microsoft Store stub (rc=49), on the 910B it is
fine; a hardcoded name risks a silent NA reading.
"""
import io

P = r'D:\cann_gcc_2026_mfg\build\devlab\entry_arms.sh'
s = io.open(P, encoding='utf-8').read()

s = s.replace('python3 - "$K"', '$PY - "$K"')
s = s.replace('python3 - "$H"', '$PY - "$H"')
s = s.replace('python3 -c "', '$PY -c "')

anchor = 'OUT=/tmp/entry_arms.tsv'
assert anchor in s
inject = ('PY=${PY:-$(command -v python3 || command -v python)}\n'
          '[ -n "$PY" ] || { echo "ABORT: no python3/python"; exit 9; }\n'
          + anchor)
s = s.replace(anchor, inject, 1)

io.open(P, 'w', encoding='utf-8').write(s)
print('python3 left :', s.count('python3'))
print('$PY uses     :', s.count('$PY'))
print('bytes        :', len(s))
