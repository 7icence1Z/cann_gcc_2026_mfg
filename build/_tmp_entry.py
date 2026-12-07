import io,re
K = io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
def dump(a,b,tag):
    print('===== %s  L%d-%d =====' % (tag,a,b))
    for i in range(a,b+1): print('%5d %s' % (i, K[i-1].rstrip()[:160]))
# 入口
for i,t in enumerate(K,1):
    if 'Process(' in t or 'SetAtomicNone' in t or 'SyncAll' in t or 'GetBlockIdx' in t:
        print('%5d %s' % (i, t.rstrip()[:150]))
