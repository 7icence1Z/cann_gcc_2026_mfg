import io
K = io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
print('--- L2289-2900 薄路径里所有 GlobalTensor / GetValue / 标量 GM 读 ---')
for i in range(2289,2900):
    s=K[i-1]
    if s.strip().startswith('//'): continue
    for k in ('GlobalTensor','GetValue','SetGlobalBuffer','a.px','a.py','ptr_x','ptr_y','a.x','a.y'):
        if k in s:
            print('%5d %s' % (i, s.strip()[:135])); break
print()
print('--- 入口 GetValue / GlobalTensor 计数 (L5885-5960) ---')
n_gv=n_gt=0
for i in range(5885,5961):
    s=K[i-1]
    if 'GetValue' in s and not s.strip().startswith('//'): n_gv+=1
    if 'GlobalTensor' in s and not s.strip().startswith('//'): n_gt+=1
print('GetValue=%d  GlobalTensor=%d' % (n_gv,n_gt))
