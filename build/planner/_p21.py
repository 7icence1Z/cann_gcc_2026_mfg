p="build/semantics_cells.tsv"
L=open(p,encoding="utf-8").read().splitlines()
out=[]
for l in L:
    out.append(l)
    if l.split("\t")[0]=="v115-suffixlocal":
        f=l.split("\t")
        f[0]="v115"
        f[-1]="同 v115-suffixlocal（14:5x 重交同一包，用于确认用例 2 每次重随机）；radius.cpp:275"
        out.append("\t".join(f))
open(p,"w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print("rows",len(out)-1)
also=[]
for l in out:
    if l.startswith("v115"): also.append(l.split("\t")[0:11])
import json;print(json.dumps(also,ensure_ascii=False)[:600])
