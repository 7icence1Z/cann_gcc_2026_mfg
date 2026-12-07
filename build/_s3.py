import re
L=open('ops/radius/v2174-add-i32-cid/op_kernel/radius.cpp',encoding='utf-8').read().splitlines()
for i,l in enumerate(L,1):
    if re.search(r'188\s*[uU]?\s*\*\s*1024|192\s*[uU]?\s*\*\s*1024|GetWithOffset|InitBuffer|TPipe|TBuf|LocalTensor<float>\s+ub\b|RadiusUbDirect', l):
        print(i, l.rstrip()[:170])
