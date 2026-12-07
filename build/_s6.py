import re
L=open('ops/radius/v2174-add-i32-cid/op_kernel/radius.cpp',encoding='utf-8').read().splitlines()
for i,l in enumerate(L,1):
    if re.search(r'\bG\s*=|GRID_MAX|gmax|GX_MAX|constexpr int G\b',l) and not l.strip().startswith('//'):
        if 4000<i<4360 or 'G =' in l or 'G=' in l: print(i,l.strip()[:140])
