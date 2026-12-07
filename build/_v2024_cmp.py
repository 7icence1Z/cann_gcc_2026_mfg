import io
def extract(path, start):
    lines=open(path,encoding='utf-8').read().split('\n')
    i=start-1; depth=0; started=False; out=[]
    while i<len(lines):
        ln=lines[i]; out.append(ln)
        for ch in ln:
            if ch=='{': depth+=1; started=True
            elif ch=='}': depth-=1
        if started and depth==0: break
        i+=1
    return '\n'.join(out)+'\n'
a=extract('ops/radius/v2019-c2logn-us4clean/op_kernel/radius.cpp',3544)
b=extract('ops/radius/v2020-csr-fast/op_kernel/radius.cpp',3544)
c=extract('ops/radius/v2022-c2direct/op_kernel/radius.cpp',3692)
print('v2019==v2020:',a==b,' v2019==v2022:',a==c,' lines',a.count('\n'))
import hashlib
for n,t in [('v2019',a),('v2020',b),('v2022',c)]:
    print(n, hashlib.md5(t.encode()).hexdigest(), t.count('\n'))
