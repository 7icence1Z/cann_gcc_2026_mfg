import io
P = r"ops\radius\v2378-csrgate\op_host\radius.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
for i in range(110, 118):
    print("%4d %s" % (i, L[i-1].rstrip()))
