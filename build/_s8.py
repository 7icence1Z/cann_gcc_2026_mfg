import re
L=open('ops/radius/v2174-add-i32-cid/op_kernel/radius.cpp',encoding='utf-8').read().splitlines()
print("--- assignments to gp / gpA / cidBase / gxa / gyp / useHalo in [4290,4590] ---")
for i in range(4290,4592):
    l=L[i-1]
    if re.search(r'\b(gp|gpA|cidBase|gxa|gyp|useHalo|haloG|HALO_GP)\b\s*=', l) and not l.strip().startswith('//'):
        print(i, l.strip()[:130])
print("--- all uses of cidBase ---")
for i,l in enumerate(L,1):
    if 'cidBase' in l: print(i, l.strip()[:130])
