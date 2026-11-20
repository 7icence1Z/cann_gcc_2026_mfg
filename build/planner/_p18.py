import os,re
vs=["v116-suffixlocalj","v120-yframej","v125-closedglobal","v134-closedlocal","v115-suffixlocal","v169-fullscan","v111-xbatch-skip","v114-suffixskip"]
out=[]
for v in vs:
    out.append("="*4+" "+v)
    d=os.path.join("ops/radius",v,"op_kernel")
    if not os.path.isdir(d): out.append(" none"); continue
    for f in sorted(os.listdir(d)):
        if not f.endswith(".cpp"): continue
        for i,l in enumerate(open(os.path.join(d,f),encoding="utf-8",errors="replace").read().splitlines()):
            s=l.strip()
            if re.search(r"\bo[01]\s*\[",s):
                out.append("  %s:%d %s"%(f,i+1,s[:120]))
open("build/planner/_writes.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print(len(out))
