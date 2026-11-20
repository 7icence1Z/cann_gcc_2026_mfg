# -*- coding: utf-8 -*-
"""把 v157 的 [CORE-BEGIN]..[CORE-END] 抽成 build/core_only.inc（仅本地验证用，不进包）。"""
import sys
sys.path.insert(0, 'tools')
import radius_hostsim as h

core = h.extract_core('ops/radius/v157-timeprobe/op_kernel/radius.cpp')
with open('build/core_only.inc', 'w', encoding='utf-8', newline='\n') as f:
    f.write(core)
print('core bytes:', len(core))
