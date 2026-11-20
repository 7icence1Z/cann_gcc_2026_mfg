import os,re
rows=[l.rstrip("\n").split("\t") for l in open("build/shotlog.tsv",encoding="utf-8") if l.strip() and not l.startswith("#")]
seen=[]
for r in rows:
    v=r[1]
    if v not in seen: seen.append(v)
pat=re.compile(r"(窗|suffix|closed|full|window|row1|row0|剔除|ignore|ignSame|\.seg|first-K|扫描|落批|ptr_y|坐标系|局部|全局|dist|K 近|门控|补位|填充|探针|probe|语义|格)")
out=[]
for v in seen:
    p=os.path.join("ops/radius",v,"NOTES.md")
    out.append("="*10+" "+v)
    if not os.path.exists(p):
        out.append("  (no NOTES.md)"); continue
    lines=open(p,encoding="utf-8").read().splitlines()
    got=[]
    for i,l in enumerate(lines):
        if pat.search(l) and len(l.strip())>8:
            got.append("  L%d| %s"%(i+1,l.strip()[:150]))
    out.extend(got[:10])
open("build/planner/_digest.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print("lines",len(out))
