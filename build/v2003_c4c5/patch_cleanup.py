# -*- coding: utf-8 -*-
"""删掉 NOPACK 诊断支（交付前必删）+ 探针里的 --nopack 开关。"""
import io
import re

p = 'ops/radius/v2003-c4c5-xband/op_kernel/radius.cpp'
s = io.open(p, encoding='utf-8').read()

pat = re.compile(r'#ifdef V2003_XBAND_NOPACK.*?#endif\n', re.S)
s2, n = pat.subn('', s)
assert n == 1, n
# 顺带把那段注释里的"诊断支"字样清掉
s2 = s2.replace('        //   \u518d\u7528 tbMax \u94b3', '        //   \u518d\u7528 tbMax \u94b3')
io.open(p, 'w', encoding='utf-8', newline='\n').write(s2)
print('radius.cpp: NOPACK removed, size=%d' % len(s2.encode('utf-8')))

p = 'build/v2003_c4c5/xband_pc.py'
s = io.open(p, encoding='utf-8').read()
s = s.replace("NOPACK = any(a == '--nopack' for a in ARGS)", "NOPACK = False  # 诊断支已在交付版删除")
s = s.replace("        '#define V2003_XBAND_NOPACK 1' if NOPACK else '',\n", "")
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('probe: NOPACK flag removed')
