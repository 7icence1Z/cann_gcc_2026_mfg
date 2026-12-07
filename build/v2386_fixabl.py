# -*- coding: utf-8 -*-
"""一次性修复 build/v2386_abl.py 里被 PowerShell 引号毁掉的 raise 语句。"""
import io

P = r'D:\cann_gcc_2026_mfg\build\v2386_abl.py'
ls = io.open(P, encoding='utf-8', newline='').read().split('\n')
assert ls[97].lstrip().startswith("raise SystemExit("), ls[97]
assert ls[100].rstrip().endswith('% PKG)'), ls[100]
new = [
    "        raise SystemExit(",
    "            '!! refuse to overwrite %s\\n'",
    "            '   current kernel is neither the parent package nor the shipped state.\\n'",
    "            '   use build/v2386_bisect.py ship to rebuild the deliverable.' % PKG)",
]
ls[97:101] = new
out = '\n'.join(ls)
assert out.count('\r') == 0
assert out.count('\ufffd') == 0
io.open(P, 'w', encoding='utf-8', newline='').write(out)
print('\n'.join(ls[88:106]))
