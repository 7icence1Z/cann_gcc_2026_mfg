
import hashlib
A = 'ops/radius/v2104-combo-c3c6-csr/'
B = 'ops/radius/v2109-c5-qtail-hist2/'
for f in ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']:
    ha = hashlib.md5(open(A + f, 'rb').read()).hexdigest()
    hb = hashlib.md5(open(B + f, 'rb').read()).hexdigest()
    print('%-34s %s  %s' % (f, 'SAME' if ha == hb else 'DIFF', ha if ha == hb else ha + ' -> ' + hb))
