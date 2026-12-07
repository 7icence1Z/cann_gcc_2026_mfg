# -*- coding: utf-8 -*-
import io
P = 'D:/cann_gcc_2026_mfg/build/v2114_verify.py'
t = io.open(P, encoding='utf-8').read()
bad = '    cases = legacy_cases() if legacy else build_cases(full)' + chr(10) + '    global legacy'
good = '    cases = legacy_cases() if legacy else build_cases(full)'
if t.count(bad) != 1:
    raise SystemExit('bad %d' % t.count(bad))
t = t.replace(bad, good)
io.open(P, 'w', encoding='utf-8', newline=chr(10)).write(t)
print('fixed')