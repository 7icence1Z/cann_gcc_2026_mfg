import re
s=open("data/statements.md",encoding="utf-8").read().splitlines()
print(len(s))
out=[]
for i,l in enumerate(s[460:610],start=461):
    if re.search(r"(32|K|k\b|max_num|neighbor|2400|4800|用例|样例|shape|形状)",l):
        out.append("%4d| %s"%(i,l.strip()[:190]))
open("build/planner/_stmt.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print(len(out))
