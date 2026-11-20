L=open("build/planner/_queue.txt",encoding="utf-8").read().splitlines()
i=[n for n,l in enumerate(L) if l.startswith("== queue-audit")]
print(i)
print("\n".join(L[i[0]:i[0]+26]) if i else "no")
