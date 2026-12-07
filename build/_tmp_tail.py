import io,re
K = io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
def dump(a,b,tag):
    print('===== %s =====' % tag)
    for i in range(a,b+1): print('%5d %s' % (i, K[i-1].rstrip()[:160]))
dump(5855,5925,'Process 尾部 + 派发')
print()
for i,t in enumerate(K,1):
    if re.search(r'\bInit\b|TILING|GetTiling|td_\.|SetGlobalBuffer|GM_ADDR', t) and i<3:
        pass
# 找 Init 定义
for i,t in enumerate(K,1):
    if 'inline void Init' in t or 'Init(' in t:
        print('%5d %s' % (i, t.rstrip()[:150]))
