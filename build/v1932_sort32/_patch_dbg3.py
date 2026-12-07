# -*- coding: utf-8 -*-
"""一次性补丁 2：dbg3 的 GEOM2 探针改挂在 G11（`nsLim` 在作用域内的那个 `if (NS < 3)`）。"""
import io

p = 'build/v1932_sort32/dbg3_v1932.py'
t = io.open(p, encoding='utf-8', newline='').read()

old = ("A_NS = '    if (NS < 3) { return false; }                                       // G13'\n"
       "DUMP_NS = '''    if (NS < 3) { return false; }   // G13\n"
       "    fprintf(stderr, \"GEOM2 NS=%d sx=%g sy=%g r=%g nsLim=%d\\\\n\",\n"
       "            (int)NS, (double)sx, (double)sy, (double)a.r, (int)nsLim);\n"
       "'''")
assert t.count(old) == 1, 'anchor A_NS 未命中'
new = ("A_NS = '        if (NS < 3) { return false; }                                   // G11'\n"
       "DUMP_NS = '''    {\n"
       "        fprintf(stderr, \"GEOM2 NS=%d sx=%g sy=%g r=%g nsLim=%d\\\\n\",\n"
       "                (int)NS, (double)sx, (double)sy, (double)a.r, (int)nsLim);\n"
       "    }\n"
       "        if (NS < 3) { return false; }                                   // G11'''")
t = t.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched dbg3 v2')
