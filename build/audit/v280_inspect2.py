# -*- coding: utf-8 -*-
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v280-secondhalf\op_kernel\radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()
lines = t.split('\n')
for i, l in enumerate(lines):
    if '[v279]' in l or 'firstHalf' in l:
        print('%4d| %s' % (i + 1, l))
print('---- 55..65 ----')
for i in range(54, 65):
    print('%4d| %s' % (i + 1, lines[i]))
