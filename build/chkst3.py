import io
L = io.open("data/statements.md", encoding="utf-8").read().splitlines()
st = next(n for n, l in enumerate(L) if l.startswith("## 04 ") and "Radius" in l)
en = next(n for n in range(st+1, len(L)) if L[n].startswith("======") or (L[n].startswith("## ") and "Radius" not in L[n]))
print("LINES", st+1, en)
for n in range(st, en):
    print(L[n])
