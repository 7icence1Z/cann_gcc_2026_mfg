# -*- coding: utf-8 -*-
import io
p = 'build/v1941_c6novs/test_v1941.py'
s = io.open(p, encoding='utf-8').read()

a = """            eh, ed, _, _ = arm_expect(m, bn, n, k, r, d, dt, by)[0], 0, 0, 0
            eh, ed = arm_expect(m, bn, n, k, r, d, dt, by)"""
b = """            eh, ed = arm_expect(m, bn, n, k, r, d, dt, by)"""
assert s.count(a) == 1, s.count(a)
s = s.replace(a, b)

a2 = """        if not any(True for _ in [0]):
            pass
"""
assert s.count(a2) == 1
s = s.replace(a2, '')

a3 = """            p = os.path.join(OUTD, '%s.%s.bn%d.T.txt' % (PKG, name, bn, 'T'))"""
assert s.count(a3) == 1
s = s.replace(a3, """            p = os.path.join(OUTD, '%s.%s.bn%d.T.txt' % (PKG, name, bn))""")

a4 = "import zlib\n"
assert s.count(a4) == 1
s = s.replace(a4, '')

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
raw = open(p, 'rb').read()
print('bytes', len(raw), 'crlf', raw.count(b'\r\n'))
import py_compile
py_compile.compile(p, doraise=True)
print('compile ok')
