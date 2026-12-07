import io,os,re,sys
def extract(path, start):
    lines=open(path,encoding='utf-8').read().split('\n')
    i=start-1
    depth=0; started=False
    out=[]
    while i<len(lines):
        ln=lines[i]
        out.append(ln)
        for ch in ln:
            if ch=='{':
                depth+=1; started=True
            elif ch=='}':
                depth-=1
        if started and depth==0:
            break
        i+=1
    return out
specs=[('v2010','ops/radius/v2010-all8-unblock/op_kernel/radius.cpp',3431),
       ('v2014','ops/radius/v2014-c3q40-il8/op_kernel/radius.cpp',3456),
       ('v2016','ops/radius/v2016-c6-fasttail/op_kernel/radius.cpp',3525),
       ('v2018','ops/radius/v2018-fix-d3mask/op_kernel/radius.cpp',3535),
       ('v2019','ops/radius/v2019-c2logn-us4clean/op_kernel/radius.cpp',3544),
       ('v2022','ops/radius/v2022-c2direct/op_kernel/radius.cpp',3692)]
os.makedirs('build/v2024_audit',exist_ok=True)
for name,p,st in specs:
    b=extract(p,st)
    out='build/v2024_audit/UbDirect_%s.txt'%name
    open(out,'w',encoding='utf-8',newline='\n').write('\n'.join(b)+'\n')
    print(name,len(b),'lines')
