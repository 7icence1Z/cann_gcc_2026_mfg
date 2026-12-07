import io
K = io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
for i in range(2396,2500): 
    s=K[i-1].rstrip()
    if s.strip().startswith('//'): continue
    print('%5d %s' % (i, s[:170]))
