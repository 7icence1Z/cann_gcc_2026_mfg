import io,re,sys
a=io.open('build/v1932_sort32/shim_sort32.h',encoding='utf-8',newline='').read()
b=io.open('build/research/2dtile/shim2dt.h',encoding='utf-8',newline='').read()
def L(s,i): return s[:i].count('\n')+1
for nm in ['g_viol','ShimViol','ShimUbOff']:
    for m in re.finditer(r'^.*'+nm+r'.*$',a,re.M):
        ln=L(a,m.start())
        if nm=='ShimUbOff' and ln>380: continue
        print('[sort32] L%d: %s'%(ln,m.group()[:150]))
print('---- ShimUbOff def ----')
i=a.index('inline long long ShimUbOff')
print(a[i-300:i+400])
print('---- shim2dt LocalTensor ----')
i=b.index('struct LocalTensor')
print(b[i:i+1200])
