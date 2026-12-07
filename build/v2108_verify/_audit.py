import hashlib, os, re
def h(p):
    b = open(p, 'rb').read()
    return hashlib.md5(b).hexdigest(), len(b), b.count(b'\r\n')
P = 'ops/radius/v2104-combo-c3c6-csr'
V = 'ops/radius/v2108-c6-csr-unlock'
fs = ['op_kernel/radius.cpp', 'op_host/radius.cpp', 'radius_tiling.h', 'tiling_key_radius.h']
tot = 0
for f in fs:
    a = h(os.path.join(P, f)); b = h(os.path.join(V, f)); tot += b[1]
    print('%-22s parent %s %7d CR=%d | v2108 %s %7d CR=%d %s' % (f, a[0], a[1], a[2], b[0], b[1], b[2], 'SAME' if a[0] == b[0] else 'DIFF'))
print('TOTAL v2108 bytes =', tot, '<399360:', tot < 399360)
for f in fs:
    t = open(os.path.join(V, f), encoding='utf-8').read()
    print(f, 'float_unsigned=', len(re.findall(r'\(float\)\s*\(\s*(?:unsigned|uint)', t)), 'Muls_int32=', t.count('Muls<int32'), 'Dup_int64=', t.count('Duplicate<int64'))
H = open(os.path.join(V, 'op_host/radius.cpp'), encoding='utf-8').read()
print('currentWorkspace[0] = 0 present:', 'currentWorkspace[0] = 0' in H)
