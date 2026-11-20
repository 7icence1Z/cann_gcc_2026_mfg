import re
s=open("tools/cell_diff.py",encoding="utf-8").read()
print(len(s))
for m in re.finditer(r"^(def |PLAN|if __name__)", s, re.M):
    i=s.rfind("\n",0,m.start())
    print(m.start(), s[m.start():m.start()+90].split("\n")[0])
