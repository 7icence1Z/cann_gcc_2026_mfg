L=open("build/planner/_refute.txt",encoding="utf-8").read().splitlines()
print(len(L))
for l in L[:3]: print(l)
for l in L:
    if l.startswith("判定") or l.startswith("存活") or l.startswith("小结"):
        print(l)
