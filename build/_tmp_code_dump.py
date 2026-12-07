import io, os
p = os.path.join(os.getcwd(), 'ops/radius/v2251-us4-noh5/op_kernel/radius.cpp')
L = io.open(p, 'r', encoding='utf-8', newline='').read().split('\n')
for i in range(2655, 2800):
    s = L[i-1]
    t = s.strip()
    if not t or t.startswith('//'): continue
    print('%d| %s' % (i, s.rstrip()[:160]))
