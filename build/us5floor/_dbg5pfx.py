# -*- coding: utf-8 -*-
"""插桩副本 zz-dbg5pfx = v2482-us4floor：统计「前缀 K 命中早退」分支的真实执行次数。
只打印，不改语义。插两个点：① 前缀命中接管成功 [PFX]；② 前缀尝试了但被拒 [PFXNO]。
"""
import io, os, shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2482-us4floor')
DST = os.path.join(ROOT, 'ops', 'radius', 'zz-dbg5pfx')
KER = os.path.join('op_kernel', 'radius.cpp')

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = os.path.join(DST, KER)
s = io.open(p, encoding='utf-8', newline='').read()

A1 = '                pfxOK = true;\n'
N1 = ('                pfxOK = true;\n'
      '                std::fprintf(stderr, "[PFX] rem=%d al=%u nq=%d\\n",\n'
      '                             (int)rem, (unsigned)al, (int)nq);\n')
A2 = '        if (!pfxOK) {\n'
N2 = ('        if (!pfxOK) {\n'
      '            if ((!segA) && (!a.seg) && (!a.ignSame) && (al > 512u) &&\n'
      '                (rem * (int32_t)512 <= (int32_t)NBB)) {\n'
      '                std::fprintf(stderr, "[PFXNO] rem=%d al=%u\\n", (int)rem, (unsigned)al);\n'
      '            }\n')

for old, new, tag in ((A1, N1, 'PFX'), (A2, N2, 'PFXNO')):
    n = s.count(old)
    if n != 1:
        raise SystemExit('anchor %s hit %d times, stop' % (tag, n))
    s = s.replace(old, new)

if '#include <cstdio>' not in s:
    s = '#include <cstdio>\n' + s
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('zz-dbg5pfx built: %d B' % len(s.encode('utf-8')))
