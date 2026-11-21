# -*- coding: utf-8 -*-
"""Pick a python that actually runs (git-bash's python3 is the MS Store stub: exists but rc=49)."""
import io

PICK = (
    'pick_py () {\n'
    '  local c\n'
    '  for c in python3 python; do\n'
    '    if command -v "$c" >/dev/null 2>&1 && "$c" -c "import sys" >/dev/null 2>&1; then\n'
    '      echo "$c"; return 0\n'
    '    fi\n'
    '  done\n'
    '  return 1\n'
    '}\n'
    'PYBIN=${PYBIN:-$(pick_py)}\n'
    '[ -n "$PYBIN" ] || { echo "ABORT: no working python3/python"; exit 9; }\n'
)

P = r'D:\cann_gcc_2026_mfg\build\devlab\entry_arms.sh'
s = io.open(P, encoding='utf-8').read()
old = ('PYBIN=${PYBIN:-$(command -v python3 || command -v python)}\n'
       '[ -n "$PYBIN" ] || { echo "ABORT: no python3/python"; exit 9; }\n')
assert old in s
s = s.replace(old, PICK, 1)
io.open(P, 'w', encoding='utf-8').write(s)
print('arms: pick_py present =', 'pick_py ()' in s, '| bytes', len(s))

T = r'D:\cann_gcc_2026_mfg\build\devlab\_test_parse.sh'
t = io.open(T, encoding='utf-8').read()
old2 = ('PYBIN=${PYBIN:-$(command -v python3 || command -v python)}\n'
        '[ -n "$PYBIN" ] || { echo "ABORT: no python"; exit 9; }\n')
assert old2 in t
t = t.replace(old2, PICK, 1)
io.open(T, 'w', encoding='utf-8').write(t)
print('test: pick_py present =', 'pick_py ()' in t)
