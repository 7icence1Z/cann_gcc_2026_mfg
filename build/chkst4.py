import io
L = io.open("data/statements.md", encoding="utf-8").read().splitlines()
print("total", len(L))
for n in range(478, 600):
    if n < len(L):
        print("%4d %s" % (n+1, L[n]))
