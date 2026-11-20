import io
L=open("build/planner/_refute.txt",encoding="utf-8").read().splitlines()
print("total",len(L))
out=[]
for i,l in enumerate(L):
    if l.startswith("【") or l.startswith("==") or "回放" in l or "复盘" in l:
        out.append("%4d %s"%(i+1,l[:110]))
io=open("build/planner/_idx.txt","w",encoding="utf-8",newline="\n")
io.write("\n".join(out)+"\n"); io.close()
print("ok")
