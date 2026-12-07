import re
b=open('ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp',encoding='utf-8').read().splitlines()
a=open('ops/radius/v2174-add-i32-cid/op_kernel/radius.cpp',encoding='utf-8').read().splitlines()
import difflib
sm=difflib.SequenceMatcher(None,b,a)
added=[]
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag in ('insert','replace'):
        for j in range(j1,j2):
            added.append((j+1,a[j]))
print("ADDED LINES:",len(added))
pats={
 'Muls<int':r'Muls\s*<\s*(int|uint)',
 'Mul<int':r'\bMul\s*<\s*(int|uint)',
 'And<int':r'\bAnd\s*<\s*(int|uint)',
 'Duplicate<int64':r'Duplicate\s*<\s*int64',
 'float(cast-unsigned':r'\(float\)\s*\(\s*\(?\s*(uint|unsigned|size_t)',
 'RoundMode':r'RoundMode::[A-Z_]+',
 'Cast':r'\bCast\s*\(',
 'Muls':r'\bMuls\s*\(',
 'Adds':r'\bAdds\s*\(',
 'Add':r'\bAdd\s*\(',
 'PipeBarrier':r'PipeBarrier\s*<',
 'GetValue':r'GetValue',
}
for name,p in pats.items():
    hits=[(ln,t.strip()) for ln,t in added if re.search(p,t)]
    print(f"\n== {name}: {len(hits)}")
    for ln,t in hits: print(f"  L{ln}: {t[:150]}")
