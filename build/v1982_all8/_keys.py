import io, sys
sys.stdout.reconfigure(encoding='utf-8')
L=io.open('ops/radius/v1982-all8-record/op_kernel/radius.cpp',encoding='utf-8',newline='').read().split('\n')
keys=['v1982','RadiusUbDirect','RadiusRunSegVec<','args_.bn','a.bn','int64_t bn','修 1/4','修 2/4','修 3/4','修 4/4']
for i,l in enumerate(L,1):
    for k in keys:
        if k in l:
            print('%4d|%s' % (i,l)); break
