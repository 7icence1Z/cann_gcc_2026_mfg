# -*- coding: utf-8 -*-
"""v219-wraplocal 生成器。

底座 ops/radius/v218-wrapscan（kernel md5 b2b1d4f8aa337bfdfd45e0f6627f824a）
唯一改动：RadiusScanQuery 内 5 处 row1 写入把全局号 j 换成批内局部号 j - xb。
改法照抄 v115 -> v198 的同一手（git diff --no-index 那 5 个 hunk）。
写文件强制 LF，写完断言无 CRLF、无控制字符。
"""
import io
import sys
import hashlib

P = 'ops/radius/v219-wraplocal/op_kernel/radius.cpp'

with io.open(P, encoding='utf-8', newline='') as f:
    text = f.read()

PAIRS = [
    ('                    o1[slot + cnt] = j + 0;',
     '                    o1[slot + cnt] = j + 0 - xb;   // [v219] row1 用批内局部号 j - xb'),
    ('                    o1[slot + cnt] = j + 1;',
     '                    o1[slot + cnt] = j + 1 - xb;   // [v219] 局部号'),
    ('                    o1[slot + cnt] = j + 2;',
     '                    o1[slot + cnt] = j + 2 - xb;   // [v219] 局部号'),
    ('                    o1[slot + cnt] = j + 3;',
     '                    o1[slot + cnt] = j + 3 - xb;   // [v219] 局部号'),
    ('                    o1[slot + cnt] = j;',
     '                    o1[slot + cnt] = j - xb;       // [v219] 局部号'),
]

for old, new in PAIRS:
    n = text.count(old)
    assert n == 1, 'expected exactly 1 occurrence, got %d for %r' % (n, old)
    text = text.replace(old, new, 1)

# 兜底：改完不许再有"裸 j"写进 row1
for bad in ('= j + 0;', '= j + 1;', '= j + 2;', '= j + 3;', '= j;'):
    assert bad not in text, 'leftover global-j row1 write: %r' % bad

data = text.encode('utf-8')
assert b'\r\n' not in data, 'CRLF leaked in'
ctrl = [c for c in text if ord(c) < 0x20 and c != '\n']
assert not ctrl, 'control char leaked: %r' % ctrl

with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)

# 回读复核（防止写盘路径又引入换行翻译）
with io.open(P, 'rb') as f:
    back = f.read()
assert b'\r\n' not in back
assert back == data
print('bytes  =', len(back))
print('lines  =', back.count(b'\n'))
print('crlf   =', back.count(b'\r\n'))
print('tab    =', back.count(b'\t'))
print('md5    =', hashlib.md5(back).hexdigest().upper())
print('o1[    =', text.count('o1['))
print('local  =', text.count('- xb;'))
