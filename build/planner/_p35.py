L=open("build/planner/_refute.txt",encoding="utf-8").read().splitlines()
out=[]
out.append("lines=%d"%len(L))
out+=L[:3]
for l in L:
    if l.startswith(("判定","存活","小结")):
        out.append(l)
open("build/planner/_hdr.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
