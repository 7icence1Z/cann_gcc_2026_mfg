import io,hashlib,re
def md5(p): return hashlib.md5(open(p,'rb').read()).hexdigest()
base='ops/radius/'
for pkg in ['v2031-big-leap','v2030-split-c2','v2032-csr-sortpool']:
    tot=0; out=[]
    for f in ['op_kernel/radius.cpp','op_host/radius.cpp','op_kernel/radius_tiling.h','op_kernel/tiling_key_radius.h']:
        p=base+pkg+'/'+f
        try:
            b=open(p,'rb').read(); tot+=len(b); out.append((f,len(b),hashlib.md5(b).hexdigest()[:16]))
        except FileNotFoundError: out.append((f,0,'-'))
    print(pkg, 'total', tot)
    for f,n,m in out: print('   %-32s %8d %s' % (f,n,m))
# anchors
k=io.open(base+'v2032-csr-sortpool/op_kernel/radius.cpp',encoding='utf-8',newline='').read().split('\n')
for pat in ['LocalTensor<float>    spA','__aicore__ inline void RadiusSort256','__aicore__ inline void RadiusSortTabs','__aicore__ inline void RadiusSortPool','__aicore__ inline bool RadiusSortCalib','bool spOK = (DD == 2)','if (spOK) { RadiusSortPool','if (spOK && a.ignSame)','if (spOK) {','} else {\n']:
    hit=[i+1 for i,l in enumerate(k) if pat in l]
    print('%-52s %s' % (pat[:50], hit[:4]))
