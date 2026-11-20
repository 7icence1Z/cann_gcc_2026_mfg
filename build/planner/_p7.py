import re
p="ops/radius/v115-suffixlocal/op_kernel/radius.cpp"
lines=open(p,encoding="utf-8").read().splitlines()
out=[]
for i,l in enumerate(lines):
    s=l.strip()
    if re.search(r"(xb|xe|yb|seg|px\[|py\[|jj|j0|o1|out1|k\]|slot)",s) and len(s)<200:
        out.append("%3d| %s"%(i+1,s))
open("build/planner/_v115.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print(len(out))
