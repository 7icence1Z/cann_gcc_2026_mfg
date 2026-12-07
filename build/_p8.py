import io
t=io.open('build/v2032_csr_sortpool/_csr40/_tu_B.cpp',encoding='utf-8',errors='replace').read().split('\n')
n=0
for i,l in enumerate(t):
    if 'error:' in l:
        n+=1
        print(i+1, l.strip()[:160])
print('total',n,'lines',len(t))
