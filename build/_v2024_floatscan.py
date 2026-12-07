import re, io
p='ops/radius/v2022-c2direct/op_kernel/radius.cpp'
s=io.open(p,encoding='utf-8').read()
lines=s.split('\n')
pat=re.compile(r'\(float\)\s*\(\s*(?:\(\s*)?(?:unsigned|uint\d+_t|\w*size_t)')
hits=[(i+1,l) for i,l in enumerate(lines) if pat.search(l)]
print('float<-unsigned direct hits:',len(hits))
for i,l in hits[:20]: print(i,l.strip()[:160])
pat2=re.compile(r'\(float\)\s*\(([^()]*(?:\([^()]*\))?[^()]*)\)')
print('--- all (float)(expr) forms, unique ---')
seen=set()
for i,l in enumerate(lines):
    for m in pat2.finditer(l):
        e=m.group(1).strip()
        key=e
        if key not in seen:
            seen.add(key)
            print(i+1,'|',e[:110])
