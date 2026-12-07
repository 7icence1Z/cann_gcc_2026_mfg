import io
L = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
for i in range(3729, 3870):
    print("%4d | %s" % (i, L[i-1].rstrip()[:186]))
