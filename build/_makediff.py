import difflib, io
b=open('ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp',encoding='utf-8').read().splitlines()
a=open('ops/radius/v2174-add-i32-cid/op_kernel/radius.cpp',encoding='utf-8').read().splitlines()
d=list(difflib.unified_diff(b,a,fromfile='v2136',tofile='v2174',lineterm='',n=6))
open('build/_diff_v2174.txt','w',encoding='utf-8').write('\n'.join(d))
print(len(d),'diff lines')
