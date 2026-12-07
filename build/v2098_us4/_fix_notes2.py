# -*- coding: utf-8 -*-
import io

p = 'ops/radius/v2098-us4-break6/NOTES.md'
s = io.open(p, encoding='utf-8', newline='').read()
rep = [
    ('### 1.1 c8 \u7684\u5199\u56de\u5e76\u53d1\uff08\u5934\u53f7\u6539\u52a8\uff0c`op_kernel/radius.cpp` L2664\u2013L2715\uff09',
     '### 1.1 c8 \u7684\u5199\u56de\u5e76\u53d1\uff08\u5934\u53f7\u6539\u52a8\uff0c`op_kernel/radius.cpp` L2675\u2013L2741\uff09'),
    ('| c8 \u5199\u56de\u5e76\u53d1\uff08L2664\u20132715\uff09 |', '| c8 \u5199\u56de\u5e76\u53d1\uff08L2675\u20132741\uff09 |'),
]
n = 0
for a, b in rep:
    if a in s:
        s = s.replace(a, b)
        n += 1
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('replaced %d / %d' % (n, len(rep)))
