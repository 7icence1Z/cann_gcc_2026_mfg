import io, difflib
a=io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
b=io.open('ops/radius/v2262-us4-chunk/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
sm=difflib.SequenceMatcher(None,a,b,autojunk=False)
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag=='equal': continue
    print('### %s  old %d-%d  new %d-%d' % (tag,i1+1,i2,j1+1,j2))
    for s in b[j1:j2]:
        print('  + '+s[:150])
