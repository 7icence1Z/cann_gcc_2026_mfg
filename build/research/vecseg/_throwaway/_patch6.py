# -*- coding: utf-8 -*-
"""真正把 r 换掉：网格 d2 是 0.25 的倍数，r ∈ {1.0,1.5,2.0} ⇒ r2 也是 0.25 的倍数 ⇒
   必然出现 d2 == r2 的精确并列，冻结参考与 kernel 在 fp32 末位上可能相反 ⇒ R 列排除它们。
   并列用例（tie-*, mid-d2-f32-k3-tie）保留但只做 K/V 对拍。"""
import io
import re

p = 'build/research/vecseg/xcheck.py'
s = io.open(p, encoding='utf-8', newline='').read()

MAP = {'1.0': '1.2', '1.5': '1.7', '2.0': '2.2'}
keep = ('tie-', 'mid-d2-f32-k3-tie')
lines = s.split('\n')
nchg = 0
for idx, ln in enumerate(lines):
    if "a(mk_case(" not in ln:
        continue
    m = re.match(r"\s*a\(mk_case\('([\w\-]+)', (\d+), (\d+), (\d+), (\d+), ([\d.]+),", ln)
    if not m:
        raise SystemExit('无法解析: ' + ln)
    name, rv = m.group(1), m.group(6)
    if name.startswith('tie-') or name in keep:
        continue
    if rv in MAP:
        lines[idx] = ln.replace(', %s,' % rv, ', %s,' % MAP[rv], 1)
        nchg += 1
s = '\n'.join(lines)
s = s.replace("a(mk_case('mid-d2-f32-k3-tie', 64, 6, 2, 3, 1.0, False, 'f32',\n              [0, 16, 32, 64], [0, 2, 4, 6], 22, ref=True))",
              "a(mk_case('mid-d2-f32-k3-tie', 64, 6, 2, 3, 1.0, False, 'f32',\n              [0, 16, 32, 64], [0, 2, 4, 6], 22, ref=False))")
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('changed %d case radii' % nchg)
