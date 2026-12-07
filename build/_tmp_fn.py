import io,re
K = io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
print('总行数', len(K))
# 函数边界
for i,t in enumerate(K,1):
    if re.match(r'^\s*(template|__aicore__|extern|inline|bool|void|struct|class)\s', t) and ('(' in t or 'struct' in t or 'class' in t):
        s=t.strip()
        if s.startswith('//'): continue
        print('%5d %s' % (i, s[:110]))
