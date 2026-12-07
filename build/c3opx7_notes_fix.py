# -*- coding: utf-8 -*-
"""把 NOTES.md 的 §3/§4 换位：按要求「§4 = 逐位等价性论证」，§3 = 形态取舍。"""
import hashlib
import io
import os

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..',
                 'ops', 'radius', 'v2376-c3opx7', 'NOTES.md')
raw = open(P, 'rb').read()
assert b'\r\n' not in raw, 'CRLF'
t = raw.decode('utf-8')
h3 = '## §3 '
h4 = '## §4 '
h5 = '## §5 '
i3, i4, i5 = t.index(h3), t.index(h4), t.index(h5)
assert i3 < i4 < i5
head, s3, s4, tail = t[:i3], t[i3:i4], t[i4:i5], t[i5:]

s4 = s4.replace('## §4 为什么用**原地串行链**，而不是 7 条独立 op（这是本包故意选的保守侧）',
                '## §3 形态：为什么用**原地串行链**，而不是 7 条独立 op（本包故意选的保守侧）')
s3 = s3.replace('## §3 逐位等价性论证（**§4 内容，编号沿用 lead 的 12 节**）',
                '## §4 逐位等价性论证（逐位、按 IEEE-754 分类讨论；我不确定的地方直接写「不确定」）')
s3 = s3.replace('§3.', '§4.')
assert '§3.' not in s3, '§3.x 没换干净'
out = head + s4 + s3 + tail

bad = [c for c in out if ord(c) < 0x20 and c not in '\n\t']
assert not bad, bad[:8]
assert '\ufeff' not in out and '\ufffd' not in out
with open(P, 'wb') as f:
    f.write(out.encode('utf-8'))
again = open(P, 'rb').read()
assert b'\r\n' not in again
n = io.open(P, encoding='utf-8', newline='').read().count('\n') + 1
print('[notes] %d B  md5=%s  lines=%d  crlf=0  ctrl=0' %
      (len(again), hashlib.md5(again).hexdigest().upper(), n))
for ln in again.decode('utf-8').split('\n'):
    if ln.startswith('## '):
        print('  ', ln)
