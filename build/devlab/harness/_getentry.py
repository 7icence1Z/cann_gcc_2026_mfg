import io, sys
sys.stdout.reconfigure(encoding='utf-8')
p = r'ops/radius/v374-vecidx/op_kernel/radius.cpp'
L = io.open(p, encoding='utf-8', newline='').read().split('\n')
keys = ['__global__', 'extern', 'TILING_KEY_IS', 'GET_TILING_DATA', 'REGISTER_TILING']
out = []
for i, l in enumerate(L):
    if any(k in l for k in keys):
        out.append(f'{i+1}: {l}')
io.open('build/devlab/harness/_entry.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
print('entry hits', len(out))
print(io.open(r'ops/radius/v374-vecidx/op_kernel/radius_tiling.h', encoding='utf-8', newline='').read())
print('---- tiling_key ----')
print(io.open(r'ops/radius/v374-vecidx/op_kernel/tiling_key_radius.h', encoding='utf-8', newline='').read())
print('---- first 40 lines of kernel ----')
print('\n'.join(L[:40]))
