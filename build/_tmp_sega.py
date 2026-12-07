import io
K = io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
for i in range(2696,2735): print('%5d %s' % (i, K[i-1].rstrip()[:150]))
print('...')
for i in range(2744,2775): print('%5d %s' % (i, K[i-1].rstrip()[:150]))
