# -*- coding: utf-8 -*-
import io

p = 'build/research/secgate/mk_notes.py'
s = io.open(p, encoding='utf-8', newline='').read()

n1 = s.count('|\u0394|')
s = s.replace('|\u0394|', '\\\\|\u0394\\\\|')

fixes = [
    ('\u4e09\u4e2a\u6df1\u5751\uff08c3/c5/c6\uff09\u5408\u8ba1\u5360\u516b\u683c\u603b\u8017\u65f6\u7684 **99.4%**\uff0c\u800c\u5b83\u4eec\u81f3\u4eca**\u4e00\u6b21\u5411\u91cf\u8def\u5f84\u90fd\u6ca1\u8fdb\u8fc7**\u3002',
     '\u56db\u4e2a\u6df1\u5751\uff08c3/c4/c5/c6\uff09\u5408\u8ba1\u5360\u516b\u683c\u603b\u8017\u65f6\u7684 **99.4%**\uff1b\u5176\u4e2d c3/c5/c6 \u4e09\u683c\u81f3\u4eca**\u4e00\u6b21\u5411\u91cf\u8def\u5f84\u90fd\u6ca1\u8fdb\u8fc7**\uff08c4 \u5df2\u5728 v326/v328 \u8def\u5f84\u4e0a\uff09\u3002'),
    ('\u89c1 \u00a73.3', '\u89c1 \u00a73.2'),
    ('\u6539\u4e86\u5374\u6539\u4e86\u7684\u6587\u4ef6\u6570 = **%d**',
     '\u6539\u4e86\u7684\u6587\u4ef6\u6570 = **%d**\uff08\u53ea\u5141\u8bb8 `op_kernel/radius.cpp`\uff09'),
    ('\u4e5f\u6c92\u52a8', '\u4e5f\u6ca1\u52a8'),
]
for a, b in fixes:
    c = s.count(a)
    print('%-40s x%d' % (a[:34], c))
    s = s.replace(a, b)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('delta-escaped', n1)
