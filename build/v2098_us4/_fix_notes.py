# -*- coding: utf-8 -*-
import io

p = 'ops/radius/v2098-us4-break6/NOTES.md'
s = io.open(p, encoding='utf-8', newline='').read()
rep = [
    ('\u5165\u53e3 5 \u6761 64 \u4f4d\u9664\u6cd5 \u2192 32 \u4f4d\uff08`op_kernel/radius.cpp` L4895\u2013L4918\uff09',
     '\u5165\u53e3 5 \u6761 64 \u4f4d\u9664\u6cd5 \u2192 32 \u4f4d\uff08`fastOK` \u7684 `tvM` \u5b89\u5168\u754c\u5728 L4934\uff0c'
     '32 \u4f4d\u7b97\u672f\u5757\u5728 L4951\u2013L4966\uff09'),
    ('`RadiusSmallDirect`(L2279\u2013L2747)', '`RadiusSmallDirect`(L2279\u2013L2745)'),
    ('`RadiusSmallDirect`(L2279\u20132747)', '`RadiusSmallDirect`(L2279\u20132745)'),
    ('| \u9020\u8868\u500d\u957f\u4e4b\u524d |', '| \u9020\u8868\u500d\u957f\u4e4b\u524d\uff08L2444\u20132445\uff09 |'),
    ('| \u89e3\u4ea4\u9519\u4e4b\u540e\uff08y\uff09 |', '| \u89e3\u4ea4\u9519\u4e4b\u540e\uff08y\uff0cL2514\u20132518\uff09 |'),
    ('| `ignSame` \u6295\u6bd2 |', '| `ignSame` \u6295\u6bd2\uff08L2577\u20132587\uff09 |'),
    ('| \u9b54\u6570\u94fe\u2464\u4e4b\u540e |', '| \u9b54\u6570\u94fe\u2464\u4e4b\u540e\uff08\u539f L2644\uff09 |'),
    ('| `kk8 == kk` \u843d\u76d8\u524d |', '| `kk8 == kk` \u843d\u76d8\u524d\uff08L2658\u20132659\uff09 |'),
    ('| \u63a9\u7801\u521d\u503c \u2192 \u9010\u884c\u6539\u5199 |', '| \u63a9\u7801\u521d\u503c \u2192 \u9010\u884c\u6539\u5199\uff08L2680\u20132681\uff09 |'),
    ('| \u63a9\u7801 \u2192 `GatherMask` |', '| \u63a9\u7801 \u2192 `GatherMask`\uff08L2685\u20132686\uff09 |'),
    ('| \u6807\u91cf\u5c3e\u4e4b\u524d |', '| \u6807\u91cf\u5c3e\u4e4b\u524d\uff08L2731\u20132732\uff09 |'),
]
n = 0
for a, b in rep:
    if a in s:
        s = s.replace(a, b)
        n += 1
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('replaced %d / %d' % (n, len(rep)))
for l in s.split('\n'):
    if 'L4934' in l or 'L2279' in l:
        print(' >', l[:170])
