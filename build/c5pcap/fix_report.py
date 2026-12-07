# -*- coding: utf-8 -*-
import io
p = r'build/c5pcap/REPORT.md'
t = io.open(p, encoding='utf-8').read()
a = '345 086 B'
b = '345 566 B'
print('size fix', t.count(a))
t = t.replace(a, b)
a2 = '4A4E7CF1D57EC4DEC3A9A7518C6CBC28'
print('md5 fix', t.count(a2))
t = t.replace(a2, '0FC1BC16249E9461AFF354B8AC223321')
print('patch cnt', t.count('7 处补丁'))
t = t.replace('7 处补丁', '8 处补丁')
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
bts = io.open(p, 'rb').read()
print('REPORT', len(bts), 'CRLF', bts.count(b'\r\n'), 'fffd', bts.decode('utf-8').count(chr(0xfffd)))
