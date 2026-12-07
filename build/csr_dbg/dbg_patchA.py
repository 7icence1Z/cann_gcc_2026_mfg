import re, shutil, os, sys
R = '/workspace/run_9502'
src = R + '/src_v2325_b4'
dst = R + '/src_dbgA'
if not os.path.isdir(dst):
    shutil.copytree(src, dst)
p = dst + '/op_kernel/radius.cpp'
t = open(p, encoding='utf-8').read()
orig = t

# (1) disable the Gather-based scan shift loop (s = 1,2,4)
a1 = "for (int32_t s = 1; s <= 4; s <<= 1) {"
a1n = "for (int32_t s = 1; s < 0; s <<= 1) {"
# (2) let the shift-add loop start at s = 1 instead of 8
a2 = "for (int32_t s = 8; s < c8; s <<= 1) {"
a2n = "for (int32_t s = 1; s < c8; s <<= 1) {"
assert t.count(a1) == 1, ('a1', t.count(a1))
assert t.count(a2) == 1, ('a2', t.count(a2))
t = t.replace(a1, a1n).replace(a2, a2n)
open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched bytes', len(orig), '->', len(t))
print('md5', __import__('hashlib').md5(t.encode()).hexdigest())
