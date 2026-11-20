# -*- coding: utf-8 -*-
import io
s = io.open(r'build\devlab\research\c4\r4_03_packprobe.sh', encoding='utf-8', newline='').read().split('\n')
for j in range(165, 200):
    print('%5d %s' % (j + 1, s[j]))
print('...')
for j in range(228, 260):
    print('%5d %s' % (j + 1, s[j]))
