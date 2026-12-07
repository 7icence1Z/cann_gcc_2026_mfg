import io, os, shutil

src = 'ops/radius/v2596-us4fast'
dst = 'build/us4fast/neg6'
if os.path.isdir(dst):
    shutil.rmtree(dst)
for f in ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
          'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
    d = os.path.join(dst, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(src, f), d)

p = os.path.join(dst, 'op_kernel/radius.cpp')
t = io.open(p, encoding='utf-8', newline='').read()
old = '''                        return;
                    }
#ifdef RADIUS_PROBE
                    RadiusProbeHook(36, 1);'''
assert t.count(old) == 1, t.count(old)
new = '''                        return;
                    }
                    return;   // NOFALL-TEST: 不屈就厚路径 => 未兑现的核会留下未写槽
#ifdef RADIUS_PROBE
                    RadiusProbeHook(36, 1);'''
t = t.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched bytes', len(t.encode('utf-8')))
