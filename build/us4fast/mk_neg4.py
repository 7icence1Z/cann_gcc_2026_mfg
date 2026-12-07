import io, os, shutil

src = 'ops/radius/v2596-us4fast'
dst = 'build/us4fast/neg4'
if os.path.isdir(dst):
    shutil.rmtree(dst)
for f in ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
          'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
    d = os.path.join(dst, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(src, f), d)

p = os.path.join(dst, 'op_kernel/radius.cpp')
t = io.open(p, encoding='utf-8', newline='').read()
old = '                    if (hit) {\n'
assert t.count(old) == 1, t.count(old)
new = (old +
       '                        // HIT-PROBE(确定版): 只毒**本核自己**的第一槽 => 失配数 == 兑现核数\n'
       '                        fa.o0[fa.q0 * ((int64_t)((tMetaLo >> 12) & 0x7Fu))] =\n'
       '                            (int64_t)(-1000 - (int64_t)tBid);\n')
t = t.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched bytes', len(t.encode('utf-8')))
