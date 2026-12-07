
import io, difflib
A = io.open(r'ops/radius/v2104-combo-c3c6-csr/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
B = io.open(r'ops/radius/v2109-c5-qtail-hist2/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
add = dele = 0
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag == 'equal': continue
    add += j2-j1; dele += i2-i1
    print('%-7s A[%d..%d] B[%d..%d]  +%d -%d' % (tag, i1+1, i2, j1+1, j2, j2-j1, i2-i1))
    for s in B[j1:j2][:6]: print('   B+ ' + s[:118])
    for s in A[i1:i2][:4]: print('   A- ' + s[:118])
print('TOTAL +%d -%d  Alines=%d Blines=%d' % (add, dele, len(A), len(B)))
