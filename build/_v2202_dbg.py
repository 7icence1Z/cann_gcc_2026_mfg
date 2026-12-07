# -*- coding: utf-8 -*-
import difflib, io, os
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
KD = os.path.join(ROOT, 'ops', 'radius')
K = 'op_kernel/radius.cpp'
def L(p):
    return io.open(os.path.join(KD, p, K), encoding='utf-8', newline='').read().split('\n')
def ops(a,b):
    sm=difflib.SequenceMatcher(None,a,b,autojunk=False)
    return [(t,i1,i2,j1,j2) for t,i1,i2,j1,j2 in sm.get_opcodes() if t!='equal']
B=L('v2136-c2-thin-unlock'); O=L('v2192-ms-tail3del'); T=L('v2174-add-i32-cid')
ev=[]
for t,i1,i2,j1,j2 in ops(B,O): ev.append((i1,i2,O[j1:j2],'ours',t))
for t,i1,i2,j1,j2 in ops(B,T): ev.append((i1,i2,T[j1:j2],'theirs',t))
ev.sort(key=lambda e:(e[0],e[1]))
out=[];pos=0
for i1,i2,nl,s,t in ev:
    assert i1>=pos,(i1,pos)
    out+=B[pos:i1]; out+=nl; pos=i2
out+=B[pos:]
M=out
print('h_bo',ops(B,O))
print()
print('h_tm',ops(T,M))
print()
for k,(t,i1,i2,j1,j2) in enumerate(ops(T,M)):
    print(k,t,'theirs',i1+1,i2,'merged',j1+1,j2,'lens',i2-i1,j2-j1)
    print('   T old:',repr(T[i1:i2])[:200])
    print('   M new:',repr(M[j1:j2])[:200])
