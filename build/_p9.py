import io
t=io.open('build/v2032_csr_sortpool/_csr40/_tu_B.cpp',encoding='utf-8',errors='replace').read().split('\n')
for i,l in enumerate(t):
    if 'RadiusSortTabs' in l or 'SetValue((uint32_t)j' in l:
        print(i+1, l.strip()[:140])
