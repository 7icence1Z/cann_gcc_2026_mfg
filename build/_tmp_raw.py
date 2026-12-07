import io
K = io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
for i in list(range(2555,2572))+list(range(2766,2784)):
    print('%5d|%s' % (i, K[i-1]))
