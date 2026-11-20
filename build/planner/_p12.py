import os,re
rows=[l.rstrip("\n").split("\t") for l in open("build/shotlog.tsv",encoding="utf-8") if l.strip() and not l.startswith("#")]
seen=[]
for r in rows:
    if r[1] not in seen: seen.append(r[1])
out=[]
for v in seen:
    d=os.path.join("ops/radius",v)
    p=os.path.join(d,"op_kernel")
    out.append("="*6+" "+v)
    if not os.path.isdir(p): out.append("  (no op_kernel)"); continue
    for f in sorted(os.listdir(p)):
        if not f.endswith((".cpp",".h")): continue
        fp=os.path.join(p,f)
        lines=open(fp,encoding="utf-8",errors="replace").read().splitlines()
        got=set()
        for i,l in enumerate(lines):
            s=l.strip()
            if re.search(r"ignSame\s*&&",s):
                key=re.sub(r"\d+","N",s)[:110]
                if key in got: continue
                got.add(key); out.append("  EXCL %s:%d %s"%(f,i+1,s[:110]))
        for i,l in enumerate(lines):
            s=l.strip()
            if re.search(r"(xe\s*=|xb\s*=|argsort|sort|j0|xj0|win\s*=|WIN_MODE)",s) and len(s)<130:
                out.append("  WIN  %s:%d %s"%(f,i+1,s[:120]))
open("build/planner/_src3.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print(len(out))
