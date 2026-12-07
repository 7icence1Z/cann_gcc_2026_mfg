# -*- coding: utf-8 -*-
"""在本臂区间内按「最长优先」删除**纯注释行**，腾出 ≥ NEED 字节。每删一行都断言它是纯注释。"""
import io

P = r'ops\radius\v2264-c3-stream\op_kernel\radius.cpp'
NEED = 900

t = io.open(P, encoding='utf-8', newline='').read()
lines = t.split('\n')

s = next(i for i, l in enumerate(lines) if l.startswith('struct RadiusC3UB'))
# 臂结束：RadiusC3Stream 函数体结束（下一个顶层 '}' 后的空行块）；取到派发点为止的安全上界
e = next(i for i, l in enumerate(lines) if 'RadiusGlobalCSR<2, true>' in l and i > s)

cand = []
for i in range(s, e):
    st = lines[i].strip()
    if st.startswith('//') and len(lines[i]) >= 30:
        cand.append((len(lines[i].encode('utf-8')) + 1, i))

cand.sort(reverse=True)
drop = set()
got = 0
for nbytes, i in cand:
    st = lines[i].strip()
    assert st.startswith('//'), (i + 1, lines[i])      # 只删纯注释
    drop.add(i)
    got += nbytes
    if got >= NEED:
        break

out = [l for i, l in enumerate(lines) if i not in drop]
assert all(not (lines[i].strip().startswith('//') is False and i in drop) for i in drop)
io.open(P, 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
b = open(P, 'rb').read()
print('删 %d 行 / %d B  ⇒ 文件 %d B  CRLF %d' % (len(drop), got, len(b), b.count(b'\r\n')))
