# -*- coding: utf-8 -*-
"""重建 v134 policy 改动前的 hostsim（仅用于产出精确 diff），不改仓库文件。

从当前 tools/radius_hostsim.py 里精确撤销 4 处 v134 改动，写入 build/radius_hostsim.pre_v134.py。
"""
import io

SRC = r'tools\radius_hostsim.py'
DST = r'build\radius_hostsim.pre_v134.py'

s = io.open(SRC, encoding='utf-8').read()
ops = [
    # 1) switch 分支
    ("    case 23: win = c.ign ? 1 : 0; rm = c.ign; rmlocal = true; break;  // [v134] 闭合批窗 + 批内号剔除\n", ''),
    # 2) ignSame 白名单
    (" || G_POLICY == 23", ''),
    # 3) pol_val
    ("'closedlocal': 23, ", ''),
    # 4) choices
    ("'closedlocal', ", ''),
]
for old, new in ops:
    n = s.count(old)
    assert n == 1, (n, old[:60])
    s = s.replace(old, new)
io.open(DST, 'w', encoding='utf-8', newline='\n').write(s)
print('wrote', DST)
