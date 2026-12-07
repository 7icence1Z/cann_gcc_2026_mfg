import io
K = io.open('ops/radius/v2251-us4-noh5/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
H = io.open('ops/radius/v2251-us4-noh5/op_host/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
print('=== kernel L2636-2672 ===')
for i in range(2636, 2673): print('%4d %s' % (i, K[i-1].rstrip()[:150]))
print('=== kernel L2762-2772 ===')
for i in range(2762, 2773): print('%4d %s' % (i, K[i-1].rstrip()[:150]))
print('=== host: cap / B / nq0 相关 ===')
for i,t in enumerate(H,1):
    if any(s in t for s in ('cap','nq0','blockDim','wide_axis','Tb','ceil','m *','m/','m /')):
        print('%4d %s' % (i, t.rstrip()[:150]))
