# -*- coding: utf-8 -*-
"""_fixdoc.py —— 把 NBFP16.md 里的行号换到 v1594 本轮（插桩后）真实行号，并改两个计数。

行号映射来源：`_nbfp16.txt`（正则抽槽，带行号）+ `_anchors.txt`（LV_MK/L1146/L1147/L1161/L1719 实测）。
"""
import io
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, 'NBFP16.md')

M = {997: 1003, 998: 1004, 999: 1005, 1000: 1006, 1001: 1007, 1002: 1008, 1003: 1009,
     1005: 1011, 1006: 1012, 1009: 1015, 1010: 1016, 1011: 1017, 1012: 1018, 1013: 1019,
     1014: 1020, 908: 914, 996: 1002, 1107: 1113, 1137: 1143, 1141: 1147, 1147: 1153,
     1150: 1156, 1560: 1719}


def main():
    s = io.open(P, encoding='utf-8', newline='').read()
    s = s.replace(u'L997\u2013L1020', u'L1003\u2013L1021')
    s = s.replace(u'L996\u2013L1020', u'L1002\u2013L1021')

    def f(mo):
        n = int(mo.group(1))
        return u'L%d' % M.get(n, n)

    s = re.sub(r'L(\d+)(?!\d)', f, s)

    s = s.replace(u'\u5341\u516d\u4f8b\u91cc\u5931\u8d25 6 \u6b21\u3001\u901a\u8fc7 10 \u6b21',
                  u'\u5341\u4e03\u4f8b\u91cc\u5931\u8d25 6 \u6b21\u3001\u901a\u8fc7 11 \u6b21')
    s = s.replace(u'16 \u4f8b\u5168 `WOK=0`', u'17 \u4f8b\u5168 `WOK=0`')

    io.open(P, 'w', encoding='utf-8', newline=chr(10)).write(s)
    print('crlf=%d len=%d' % (s.count(chr(13)), len(s)))


main()
