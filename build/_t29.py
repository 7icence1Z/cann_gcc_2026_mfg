import io
P = r"build\real_shape_bn40.py"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
print("total %d lines" % len(L))
for i in range(70, min(200, len(L)+1)):
    print("%4d | %s" % (i, L[i-1].rstrip()[:178]))
