L=open("build/planner/_queue.txt",encoding="utf-8").read().splitlines()
idx=[n for n,l in enumerate(L) if l.startswith("== queue-audit")]
out=[]
if idx:
    out=L[idx[0]:idx[0]+26]
open("build/planner/_qa.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print(len(out))
