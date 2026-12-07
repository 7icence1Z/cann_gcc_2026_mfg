import io, re
L = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
for i, s in enumerate(L, 1):
    if re.search(r"\bspOK\b", s):
        print("%4d | %s" % (i, s.strip()[:178]))
