import difflib,re
b=open('ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp',encoding='utf-8').read().splitlines()
a=open('ops/radius/v2174-add-i32-cid/op_kernel/radius.cpp',encoding='utf-8').read().splitlines()
sm=difflib.SequenceMatcher(None,b,a)
added=[(j+1,a[j]) for tag,i1,i2,j1,j2 in sm.get_opcodes() if tag in('insert','replace') for j in range(j1,j2)]
out=[]
for name,p in {'Adds':r'\bAdds\s*\(','Add':r'\bAdd\s*\(','Cast':r'\bCast\s*\(','PipeBarrier':r'PipeBarrier\s*<'}.items():
    hits=[(ln,t.strip()) for ln,t in added if re.search(p,t) and not t.strip().startswith('//')]
    out.append(f"== {name}: {len(hits)}")
    out+= [f"  L{ln}: {t[:160]}" for ln,t in hits]
open('build/_addscan.txt','w',encoding='utf-8').write('\n'.join(out))
print('ok',len(added))
