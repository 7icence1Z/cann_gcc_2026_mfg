# -*- coding: utf-8 -*-
import hashlib, io
BT = chr(96)
D = 'D:/cann_gcc_2026_mfg/ops/radius/v2114-c6-csr-true/'
b = open(D + 'op_kernel/radius.cpp', 'rb').read()
nl = b.count(b'\n')
md5 = hashlib.md5(b).hexdigest()
P = D + 'NOTES.md'
t = io.open(P, encoding='utf-8').read()
i = t.index('| ' + '本包 kernel' + ' |')
j = t.index(chr(10), i)
crlf = BT + chr(92) + 'r' + chr(92) + 'n' + BT
row = '| 本包 kernel | ' + BT + 'op_kernel/radius.cpp' + BT + '，' + str(len(b)) + ' B / ' + str(nl) + ' 行，md5 ' + BT + md5 + BT + '，LF only（' + crlf + ' = 0）|'
t = t[:i] + row + t[j:]
t = t.replace('107 行改动', '110 行改动')
io.open(P, 'w', encoding='utf-8', newline=chr(10)).write(t)
print('bytes=%d lines=%d md5=%s' % (len(b), nl, md5))
print('placeholder:', t.count('PLACEHOLDER'), 'ctrl:', [hex(ord(c)) for c in t if ord(c) < 32 and c not in chr(10) + chr(9)])
print([l for l in t.split(chr(10)) if '本包 kernel' in l or '差分' in l])