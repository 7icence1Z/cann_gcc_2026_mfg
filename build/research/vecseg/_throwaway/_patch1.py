# -*- coding: utf-8 -*-
import io

p = 'build/research/vecseg/xcheck.py'
s = io.open(p, encoding='utf-8', newline='').read()
pairs = [
    ("    case = REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)\n    case.name = name\n    return case",
     "    case = REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)\n    return (name, case)"),
    ("    for ci, c in enumerate(cases):", "    for cname, c in cases:"),
    ("o, err = run(c, mode, c.name)", "o, err = run(c, mode, cname)"),
    ("'用例 %s mode=%d 运行失败：%s' % (c.name, mode, err)",
     "'用例 %s mode=%d 运行失败：%s' % (cname, mode, err)"),
    ("% (gname, c.name, d, k, c.r", "% (gname, cname, d, k, c.r"),
    ("dup_notes.append((c.name, ndup,", "dup_notes.append((cname, ndup,"),
    ("dup_notes.append((c.name + ' [nodup 与出厂不同]', 0, 0))",
     "dup_notes.append((cname + ' [nodup 与出厂不同]', 0, 0))"),
]
for a, b in pairs:
    if a not in s:
        raise SystemExit('MISS: ' + a[:60])
    s = s.replace(a, b)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok')
