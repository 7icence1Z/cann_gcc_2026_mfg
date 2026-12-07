import io
p = r'build/v1850_c3vec/_c3vec_block.cpp'
t = io.open(p, encoding='utf-8', newline='').read()
a = '// [\u4fee 2 \u00b7 \u771f\u673a\u5fc5\u70b8] \u4e0b\u4e00\u8f6e `sp*2` \u8bfb\u7684\u6b63\u662f\u672c\u62a1\u521a\u5199\u7684 [sp,2sp)\uff0c\u540c\u4e00 UB \u7684 RAW'
b = a.replace('\u672c\u62a1', '\u672c\u8f6e')
assert t.count(a) == 1, ('A', t.count(a))
t = t.replace(a, b)
c = '//   \uff08\u540c\u81c2 L2290/L2292 \u7684 `SetValue` \u6295\u6bd2\u4e5f\u662f\u8fd9\u4e48\u5199\u7684\uff09\u3002'
d = '//   \uff08\u540c\u81c2 `d2.SetValue(GRID_FAR)` \u7684\u6295\u6bd2\u5904\u4e5f\u662f\u8fd9\u4e48\u5199\u7684\uff0c\u90a3\u4e24\u5904\u672c\u6765\u5c31\u7528\u7684 `PIPE_ALL`\uff09\u3002'
assert t.count(c) == 1, ('C', t.count(c))
t = t.replace(c, d)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
bb = io.open(p, 'rb').read()
print('lines', bb.count(b'\n'), 'CRLF', bb.count(b'\r\n'), 'bytes', len(bb))
for i, l in enumerate(bb.decode('utf-8').split('\n')):
    if 'sp*2' in l or 'PIPE_ALL' in l and 'GRID_FAR' in l:
        print(i + 1, l.strip()[:96])
