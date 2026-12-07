import io
P = r"build\real_shape_bn40.py"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
for i in range(1, min(70, len(L)+1)):
    print("%4d | %s" % (i, L[i-1].rstrip()[:176]))
