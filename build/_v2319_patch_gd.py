# -*- coding: utf-8 -*-
"""给 v2319 探针补 GM->UB 读侧逐行归因。"""
import io

P = 'build/v2319_c6stage.py'
t = io.open(P, encoding='utf-8').read()

a = ' static long long g_line_pdb[40000] = {0};'
b = (a + ' static long long g_line_gd[40000] = {0};'
         ' static long long g_line_gdb[40000] = {0};')
n = t.count(a)
assert n == 2, 'decl anchor count=%d' % n
t = t.replace(a, b)

old = '    if (AscendC::g_line_put[i])'
new = ('    if (AscendC::g_line_gd[i])\n'
       '      fprintf(stderr, "@@R %d %lld %lld\\n", i, AscendC::g_line_gd[i], AscendC::g_line_gdb[i]);\n'
       '    if (AscendC::g_line_put[i])')
assert t.count(old) == 1, 'dump anchor'
t = t.replace(old, new)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('decl=%d dump=%d' % (t.count('g_line_gd'), t.count('@@R')))
