import io
K = io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
def dump(a,b):
    for i in range(a,b+1): print('%5d %s' % (i, K[i-1].rstrip()[:170]))
print('===== RadiusSmallDirect 准入 L2289-2345 ====='); dump(2289,2345)
print(); print('===== 缓冲/点 DMA/造表 L2400-2500 ====='); dump(2400,2500)
