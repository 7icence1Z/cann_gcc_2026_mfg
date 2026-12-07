import hashlib, io, os, difflib
P='ops/radius/v2058-t8-halo2d-ycast/op_kernel/radius.cpp'
N='ops/radius/v2059-us4-directcs/op_kernel/radius.cpp'
a=io.open(P,encoding='utf-8',newline='').read().split('\n')
b=io.open(N,encoding='utf-8',newline='').read().split('\n')
sm=difflib.SequenceMatcher(None,a,b,autojunk=False)
print('parent lines',len(a),'new lines',len(b))
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag=='equal': continue
    print('%-8s parent L%d-%d (%d)  ->  new L%d-%d (%d)  [+%d]'%(tag,i1+1,i2,i2-i1,j1+1,j2,j2-j1,(j2-j1)-(i2-i1)))
print()
for d in ('ops/radius/v2059-us4-directcs','ops/radius/v2059-us4-directcs/op_kernel','ops/radius/v2059-us4-directcs/op_host'):
    for f in sorted(os.listdir(d)):
        p=os.path.join(d,f)
        if not os.path.isfile(p): continue
        raw=open(p,'rb').read()
        print('%-46s %9d B  CRLF=%-4d md5=%s'%(p,len(raw),raw.count(b'\r\n'),hashlib.md5(raw).hexdigest().upper()))
tot=0
for r,_,fs in os.walk('ops/radius/v2059-us4-directcs'):
    for f in fs: tot+=os.path.getsize(os.path.join(r,f))
print('TOTAL 4 files =',tot,'B   (<399360:',tot<399360,')')
