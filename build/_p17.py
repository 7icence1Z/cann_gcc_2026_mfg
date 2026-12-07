import hashlib
for p in ['ops/radius/v2032-csr-sortpool/op_kernel/radius.cpp','ops/radius/v2031-big-leap/op_kernel/radius.cpp']:
    print(p, hashlib.md5(open(p,'rb').read()).hexdigest())
