import hashlib, json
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
specs=[('v2010-all8-unblock',3431),('v2014-c3q40-il8',3456),('v2015-d3-gmask',3525),('v2016-c6-fasttail',3525),
       ('v2018-fix-d3mask',3535),('v2019-c2logn-us4clean',3544),('v2020-csr-fast',3544),('v2022-c2direct',3692)]
for p,st in specs:
    t=extract('ops/radius/%s/op_kernel/radius.cpp'%p,st)
    print('%-24s L%-5d lines=%-4d md5=%s' % (p,st,t.count('\n'),hashlib.md5(t.encode()).hexdigest()))
