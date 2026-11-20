# -*- coding: utf-8 -*-
import io
s = io.open(r'build\devlab\research\c4\r4_03_packprobe.sh', encoding='utf-8', newline='').read()
i = s.find('meta.txt')
i = s.find('meta.txt', i + 5)
j = s.find('open(', 0)
k = s.rfind('m = ', 0, s.find('open(H'))
print(s[max(0, s.find('open(H') - 2000):s.find('open(H') + 120])
