import io
K = io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
print('=== 2354-2396 偏移 ===')
for i in range(2354,2397):
    s=K[i-1].rstrip()
    if s.strip().startswith('//'): continue
    print('%5d %s' % (i, s[:160]))
print()
print('=== 2795-2900 尾声 ===')
for i in range(2795,2901):
    s=K[i-1].rstrip()
    if s.strip().startswith('//'): continue
    print('%5d %s' % (i, s[:160]))
