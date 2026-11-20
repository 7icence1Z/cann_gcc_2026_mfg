# -*- coding: utf-8 -*-
"""生成本会话私有的 hostsim 副本，避免与其他并发 agent 抢 build/radius_sim.exe。

只改一处：BUILD 指向 build/grid/sim（私有编译目录）。其余与 tools/radius_hostsim.py 逐字节相同。
"""
import os
import hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
src_path = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
dst_path = os.path.join(ROOT, 'build', 'grid', 'hostsim.py')
os.makedirs(os.path.join(ROOT, 'build', 'grid', 'sim'), exist_ok=True)

src = open(src_path, encoding='utf-8').read()
old = "BUILD = os.path.join(ROOT, 'build')"
assert old in src, 'BUILD 行没找到，工具已改版'
new = "BUILD = os.path.join(ROOT, 'build', 'grid', 'sim')"
out = src.replace(old, new)
open(dst_path, 'w', encoding='utf-8', newline='\n').write(out)
print('src md5', hashlib.md5(src.encode('utf-8')).hexdigest())
print('dst md5', hashlib.md5(out.encode('utf-8')).hexdigest())
print('written', dst_path)
