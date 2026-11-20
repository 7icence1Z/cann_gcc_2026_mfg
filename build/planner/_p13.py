import os,re
rows=[l.rstrip("\n").split("\t") for l in open("build/shotlog.tsv",encoding="utf-8") if l.strip() and not l.startswith("#")]
seen=[]
for r in rows:
    if r[1] not in seen: seen.append(r[1])
out=[]
for v in seen:
    d=os.path.join("ops/radius",v,"op_kernel")
    out.append("="*4+" "+v)
    if not os.path.isdir(d): out.append("  (none)"); continue
    seen_ex=set()
    for f in sorted(os.listdir(d)):
        if not f.endswith((".cpp",".h")): continue
        for i,l in enumerate(open(os.path.join(d,f),encoding="utf-8",errors="replace").read().splitlines()):
            s=l.strip()
            m=re.search(r"ignSame\s*&&\s*\(?([^)]*)\)?\s*==",s)
            if m:
                e=re.sub(r"\s+","",m.group(0))
                if e in seen_ex: continue
                seen_ex.add(e); out.append("  EX %s:%d %s"%(f,i+1,e[:90]))
open("build/planner/_src4.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print(len(out))
