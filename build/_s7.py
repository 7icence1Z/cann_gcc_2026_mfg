import re
L=open('ops/radius/v2174-add-i32-cid/op_kernel/radius.cpp',encoding='utf-8').read().splitlines()
for i,l in enumerate(L,1):
    if re.search(r'\bpS[XZYJ]\b\s*=|hSX|pQX\b\s*=|__gm__\s*float\s*\*\s*pS|auto\s+pS',l):
        print(i,l.strip()[:160])
