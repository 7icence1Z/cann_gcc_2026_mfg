import io
P = r"build\research\2dtile\ab2dt.py"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
for i in range(160, 232):
    print("%4d | %s" % (i, L[i-1].rstrip()[:176]))
