# -*- coding: utf-8 -*-
"""Rename the interpreter variable $PY -> $PYBIN (it collided visually with the heredoc tag PY)."""
import io

P = r'D:\cann_gcc_2026_mfg\build\devlab\entry_arms.sh'
s = io.open(P, encoding='utf-8').read()

s = s.replace('PY=${PY:-$(command -v python3 || command -v python)}',
              'PYBIN=${PYBIN:-$(command -v python3 || command -v python)}')
s = s.replace('[ -n "$PY" ] || { echo "ABORT: no python3/python"; exit 9; }',
              '[ -n "$PYBIN" ] || { echo "ABORT: no python3/python"; exit 9; }')
s = s.replace('$PY - "$K"', '$PYBIN - "$K"')
s = s.replace('$PY - "$H"', '$PYBIN - "$H"')
s = s.replace('$PY -c "', '$PYBIN -c "')

io.open(P, 'w', encoding='utf-8').write(s)
print('PYBIN uses :', s.count('$PYBIN'))
print('$PY left   :', s.count('$PY'))
print('bytes      :', len(s))

# unit test: same detection
T = r'D:\cann_gcc_2026_mfg\build\devlab\_test_parse.sh'
t = io.open(T, encoding='utf-8').read()
t = t.replace('set +e\n', 'set +e\nPYBIN=${PYBIN:-$(command -v python3 || command -v python)}\n'
                          '[ -n "$PYBIN" ] || { echo "ABORT: no python"; exit 9; }\n', 1)
t = t.replace('python3 -c "', '$PYBIN -c "')
io.open(T, 'w', encoding='utf-8').write(t)
print('test uses  :', t.count('$PYBIN'))
