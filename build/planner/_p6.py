import os,re
rows=[l.rstrip("\n").split("\t") for l in open("build/shotlog.tsv",encoding="utf-8") if l.strip() and not l.startswith("#")]
seen=[]
for r in rows:
    if r[1] not in seen: seen.append(r[1])
out=[]
for v in seen:
    d=os.path.join("ops/radius",v); out.append("="*6+" "+v)
    for sub in ("op_host","op_kernel"):
        p=os.path.join(d,sub)
        if not os.path.isdir(p): continue
        for f in sorted(os.listdir(p)):
            if not f.endswith((".cpp",".h")): continue
            fp=os.path.join(p,f); tag=f
            try: lines=open(fp,encoding="utf-8",errors="replace").read().splitlines()
            except OSError: continue
            for i,l in enumerate(lines):
                s=l.strip()
                if re.search(r"args_\.seg\s*=",s): out.append("  SEG %s:%d %s"%(tag,i+1,s[:100]))
                elif re.search(r"^\w*ignSame\w*\s*=|args_\.ignSame\s*=",s): out.append("  IGN %s:%d %s"%(tag,i+1,s[:100]))
                elif re.search(r"(o1\[j0\]|\[o1\]|o1\[o0|o1\[j\])\s*=",s): out.append("  O1  %s:%d %s"%(tag,i+1,s[:100]))
open("build/planner/_src2.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print(len(out))
