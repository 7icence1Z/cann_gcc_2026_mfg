# -*- coding: utf-8 -*-
"""_align2.py —— 从 _align_grep.txt 里筛出「官方/本仓关于 GM 基址对齐」的最强几条。"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '_align_grep.txt')
KEYS = (u'64 \u5b57\u8282\u5bf9\u9f50', u'64\u5b57\u8282\u5bf9\u9f50', u'aclrtMalloc',
        u'\u57fa\u5740\u5bf9\u9f50', u'\u57fa\u5740 32', u'\u8d77\u59cb\u5730\u5740')
seen = set()
out = []
for line in io.open(SRC, encoding='utf-8', newline='').read().split(chr(10)):
    low = line
    if not any(k in low for k in KEYS):
        continue
    key = low.split(':', 1)[-1][:120]
    if key in seen:
        continue
    seen.add(key)
    out.append(low[:230])
io.open(os.path.join(HERE, '_align2.txt'), 'w', encoding='utf-8', newline=chr(10)).write(chr(10).join(out))
print(len(out))
