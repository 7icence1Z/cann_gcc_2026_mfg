# -*- coding: utf-8 -*-
import io
import re
s = io.open(r'build\devlab\research\c4\r4_03_packprobe.sh', encoding='utf-8', newline='').read().split('\n')
for j in range(196, 275):
    line = s[j]
    if re.search(r'\bal\b|\bnvu\b|\bvalid\b|\bNBP\b|W =|const uint32_t W', line):
        print('%5d %s' % (j + 1, line))
