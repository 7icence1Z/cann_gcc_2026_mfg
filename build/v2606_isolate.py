# -*- coding: utf-8 -*-
# 临时隔离包（用完即删）：把 v2606-c5fast 的两个旋钮各自关掉，定位 c5 回归
import io, os, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2606-c5fast')
WHAT = sys.argv[1] if len(sys.argv) > 1 else 'nocut'

if WHAT == 'nocut':
    DST = os.path.join(ROOT, 'ops', 'radius', 'v2607-tmpnocut')
    OLD = "    if (DD != 3) { return; }\n"
    NEW = "    return;\n    if (DD != 3) { return; }\n"
else:
    DST = os.path.join(ROOT, 'ops', 'radius', 'v2608-tmpgrid12')
    OLD = "                const int32_t cp = (ci == 0) ? 1000 : 1728;"
    NEW = "                const int32_t cp = (ci == 0) ? 1728 : 1000;"

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
K = os.path.join(DST, 'op_kernel', 'radius.cpp')
s = io.open(K, encoding='utf-8', newline='').read()
n = s.count(OLD)
if n != 1:
    print('FATAL %s hit %d' % (WHAT, n))
    sys.exit(1)
s = s.replace(OLD, NEW, 1)
io.open(K, 'w', encoding='utf-8', newline='\n').write(s)
print('made %s (%s)' % (DST, WHAT))
