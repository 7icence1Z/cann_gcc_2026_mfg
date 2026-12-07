import io
K = io.open('ops/radius/v2221-s4pack-c4dma/op_kernel/radius.cpp','r',encoding='utf-8',newline='').read().split('\n')
print('--- ignSame / ign 在薄路径 L2289-2900 的出现 ---')
for i in range(2289,2901):
    s=K[i-1]
    if s.strip().startswith('//'): continue
    if 'ign' in s: print('%5d %s' % (i, s.strip()[:150]))
print()
print('--- L2554-2650 非注释 ---')
for i in range(2554,2651):
    s=K[i-1].strip()
    if s and not s.startswith('//'): print('%5d %s' % (i, s[:160]))
