import io

P = 'ops/radius/v2013-global-csr/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in s

old1 = """    gmn[2] = 0.0f; gmx[2] = 0.0f;"""
new1 = """    if (DD == 2) { gmn[2] = 0.0f; gmx[2] = 0.0f; }   // D=2 的第 3 维不参与网格"""
assert s.count(old1) == 1
s = s.replace(old1, new1)

old2 = """    gn[2] = 1; cs[2] = 1.0f; iv[2] = 1.0f;"""
new2 = """    if (DD == 2) { gn[2] = 1; cs[2] = 1.0f; iv[2] = 1.0f; }   // 只在 D=2 时占位，D=3 保留真网格"""
assert s.count(old2) == 1
s = s.replace(old2, new2)

data = s.encode('utf-8')
io.open(P, 'wb').write(data)
print('v2013 radius.cpp', len(data), 'CRLF', data.count(b'\r\n'))

# --- 用例矩阵：`r=2.0` 在 span=2 的盒子里 ⇒ cs=r=span ⇒ gn=1 ⇒ 一致回退（那是退化用例的形态，
#     不能当"稠密 h>K"用例）⇒ 稠密档改成 r 略小于 span/G 档次：r=0.4/0.5 且池 ≤ 2048。
T = 'build/v2013_csr/test_csr40.py'
t = io.open(T, encoding='utf-8', newline='').read()
old3 = """    ('dense-d2-hgtk-ign',      8192,  2048,  2, 64, 2.00, 0,  1,  1, 1),
    ('dense-d3-f16-hgtk',     4096,  1024,  3, 32, 2.00, 1,  0,  0, 1),"""
new3 = """    ('dense-d2-hgtk-ign',     4096,  1024,  2, 64, 0.40, 0,  1,  1, 1),
    ('dense-d3-f16-hgtk',     4096,  1024,  3, 32, 0.50, 1,  0,  0, 1),"""
assert t.count(old3) == 1
t = t.replace(old3, new3)
io.open(T, 'w', encoding='utf-8', newline='\n').write(t)
print('patched test cases')
