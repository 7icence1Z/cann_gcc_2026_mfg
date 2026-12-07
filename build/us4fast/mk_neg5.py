import io, os, shutil

src = 'ops/radius/v2596-us4fast'
dst = 'build/us4fast/neg5'
if os.path.isdir(dst):
    shutil.rmtree(dst)
for f in ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
          'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
    d = os.path.join(dst, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(src, f), d)

p = os.path.join(dst, 'op_kernel/radius.cpp')
t = io.open(p, encoding='utf-8', newline='').read()
old = '                    fa.r2  = cvR2.f;\n'
assert t.count(old) == 1, t.count(old)
new = ('                    fa.r2  = cvR2.f;\n'
       '                    fa.r2  = 0.0f;   // NEG-POISON: 半径归零 => 若薄路径真跑，几乎全槽变 -1\n')
t = t.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched bytes', len(t.encode('utf-8')))
