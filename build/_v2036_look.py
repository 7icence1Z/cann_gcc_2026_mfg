# -*- coding: utf-8 -*-
import io
P = r'D:\cann_gcc_2026_mfg\build\v2036_c6_ubxband\test_ubxband40.py'
s = io.open(P, encoding='utf-8').read()
i = s.index('COUNTERS = r')
print(s[i:i + 2100])
print('==== case row print ====')
k = s.find('nb=')
while k > 0:
    print('---', k)
    print(s[max(0, k - 500):k + 300])
    break
