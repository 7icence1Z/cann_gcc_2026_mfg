# -*- coding: utf-8 -*-
"""_fixnum.py —— 把 HITPAD.md 里的 kernel 体积/md5/crc32 换到第三轮（带九项 bs 插桩）那一版。

新读数出处：`_chk.py`（144 895 B / md5 073B1B7A… / 花括号 448=448 / CR=0）
+ `_golden_cmp.py`（crc32 4CE34977 → 939327F3）。
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, 'HITPAD.md')

REPL = [
    (u'`143 501 B` / `2333 \u884c` / LF-only', u'`144 895 B` / `2360 \u884c` / LF-only'),
    (u'md5 `C659FDE65023C931CEF48BE28F344D15`**', u'md5 `073B1B7A7E9F98AD91E205E7A157A83E`**'),
    (u'crc32 `4CE34977` \u2192 `839EA6D6`', u'crc32 `4CE34977` \u2192 `939327F3`'),
    (u'> **\u7b2c\u4e8c\u8f6e\u8ffd\u52a0\uff08\u540c\u4e00\u4efd `md5 C659FDE6\u2026` \u4e0a\u5168\u90e8\u91cd\u8dd1\u8fc7\uff09**',
     u'> **\u7b2c\u4e09\u8f6e\u8ffd\u52a0\uff08\u540c\u4e00\u4efd `md5 073B1B7A\u2026`\u3001'
     u'\u5e26\u4e5d\u9879 `bs` \u63d2\u6869\u7684\u7248\u672c\u4e0a\u5168\u90e8\u91cd\u8dd1\u8fc7\uff09**'),
    (u'`143 501 B` / md5 `C659FDE65023C931CEF48BE28F344D15`',
     u'`144 895 B` / md5 `073B1B7A7E9F98AD91E205E7A157A83E`'),
    (u'\u82b1\u62ec\u53f7 438=438', u'\u82b1\u62ec\u53f7 448=448'),
]


def main():
    s = io.open(P, encoding='utf-8', newline='').read()
    for a, b in REPL:
        if a in s:
            s = s.replace(a, b)
        else:
            print(u'!! \u672a\u547d\u4e2d: %s' % a[:40])
    io.open(P, 'w', encoding='utf-8', newline=chr(10)).write(s)
    print(u'crlf=%d  \u6b8b\u7559 C659=%s  839EA6D6=%s  143 501=%s'
          % (s.count(chr(13)), u'C659' in s, u'839EA6D6' in s, u'143 501' in s))


main()
