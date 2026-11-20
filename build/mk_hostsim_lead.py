# -*- coding: utf-8 -*-
"""lead 专用的 hostsim 副本：把固定输出名改成 per-pid，避免和并发 subagent 抢 build/radius_sim.exe。
（AGENTS.md §8.3：共享工具 + 固定临时文件名 ⇒ 并发时静默串味，症状是"和基线一模一样"。）
"""
import re
from pathlib import Path

src = Path(r'tools\radius_hostsim.py')
dst = Path(r'build\hostsim_lead.py')
s = src.read_text(encoding='utf-8')

# 生成 .cpp / .exe 的地方加 pid 后缀
s = s.replace("src = os.path.join(BUILD, 'radius_sim.cpp')",
              "src = os.path.join(BUILD, 'radius_sim_%d.cpp' % os.getpid())")
s = s.replace("exe = os.path.join(BUILD, 'radius_sim.exe')",
              "exe = os.path.join(BUILD, 'radius_sim_%d.exe' % os.getpid())")
s = s.replace("exe = os.path.join(BUILD, 'radius_half.exe')",
              "exe = os.path.join(BUILD, 'radius_half_%d.exe' % os.getpid())")
s = s.replace("src = os.path.join(BUILD, 'radius_half.cpp')",
              "src = os.path.join(BUILD, 'radius_half_%d.cpp' % os.getpid())")

assert 'os.getpid()' in s
assert 'import os' in s or 'import os\n' in s
dst.write_text(s, encoding='utf-8', newline='\n')
print('hostsim_lead.py written, getpid occurrences =', s.count('os.getpid()'))
