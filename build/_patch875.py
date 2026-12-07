# -*- coding: utf-8 -*-
"""一次性补丁：把 `capacity` 在命名空间级断言里改成 `RadiusCellUB::capacity`，并去掉 `_golden_cmp.py` 的转义告警。"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
p = ROOT / 'build' / '_mk875.py'
t = p.read_text(encoding='utf-8')
a = '(size_t)capacity*4 + (size_t)(capacity/8)'
b = '(size_t)RadiusCellUB::capacity*4 + (size_t)(RadiusCellUB::capacity/8)'
assert t.count(a) == 1, t.count(a)
t = t.replace(a, b)
a2 = '2*(size_t)capacity*4'
b2 = '2*(size_t)RadiusCellUB::capacity*4'
assert t.count(a2) == 1, t.count(a2)
t = t.replace(a2, b2)
p.write_text(t, encoding='utf-8', newline='\n')

q = ROOT / 'build' / '_golden_cmp.py'
s = q.read_text(encoding='utf-8')
head = '# -*- coding: utf-8 -*-\n"""'
if s.count(head) == 1:
    s = s.replace(head, '# -*- coding: utf-8 -*-\nr"""', 1)
    q.write_text(s, encoding='utf-8', newline='\n')

print('patched; golden CRLF =', q.read_bytes().count(b'\r\n'),
      '; mk CRLF =', p.read_bytes().count(b'\r\n'))
