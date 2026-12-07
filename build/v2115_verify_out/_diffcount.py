import io, difflib
P='ops/radius/v2102-c3-csr-unlock/op_host/radius.cpp'
Q='ops/radius/v2115-us4-floor-break/op_host/radius.cpp'
K='op_kernel/radius.cpp'
def L(p): return io.open(p,encoding='utf-8').read().split(chr(10))
a=L(P); b=L(Q)
sm=difflib.SequenceMatcher(None,a,b)
add=0; com=0; rep=0
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag=='insert':
        add+=j2-j1; com+=sum(1 for l in b[j1:j2] if l.strip().startswith('//'))
    elif tag=='replace':
        rep+=j2-j1; com+=sum(1 for l in b[j1:j2] if l.strip().startswith('//'))
print('host lines', len(a), '->', len(b), 'insert', add, 'replace', rep, 'comment', com)
k1=L('ops/radius/v2102-c3-csr-unlock/'+K); k2=L('ops/radius/v2115-us4-floor-break/'+K)
sm2=difflib.SequenceMatcher(None,k1,k2)
for tag,i1,i2,j1,j2 in sm2.get_opcodes():
    if tag!='equal': print('kernel', tag, 'parent', i1+1, i2, '-> new', j1+1, j2)
print('kernel lines', len(k1), '->', len(k2))