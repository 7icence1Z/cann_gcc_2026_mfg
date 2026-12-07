import io, os, re
def rd(p): return io.open(p,'r',encoding='utf-8',newline='').read().split('\n')
A = rd('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp')
B = rd('ops/radius/v2251-us4-noh5/op_kernel/radius.cpp')
for tag,S in (('v2221',A),('v2251',B)):
    print('=== %s: 所有含 tmpf / cS 的行 ===' % tag)
    for i,t in enumerate(S,1):
        if ('tmpf' in t or re.search(r'\bcS\b', t)):
            print('%5d %s' % (i, t.rstrip()[:150]))
    print()
