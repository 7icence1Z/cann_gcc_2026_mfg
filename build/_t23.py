import io, re
P = r"build\research\2dtile\ab2dt.py"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
for i, s in enumerate(L, 1):
    if re.match(r"\s*def cloud\b", s):
        for k in range(i, min(i + 14, len(L) + 1)):
            print("%4d | %s" % (k, L[k-1].rstrip()[:176]))
        print("---")
