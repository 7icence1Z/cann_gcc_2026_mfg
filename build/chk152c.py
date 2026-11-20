import io
L = io.open("tools/radius_hostsim.py", encoding="utf-8").read().split("\n")
for n, l in enumerate(L):
    if ("int64_t cnt = 0;" in l) or ("const int64_t sb" in l) or ("sb * c.K + cnt" in l) or ("int64_t yb =" in l) or ("for (int64_t i = " in l):
        print(n+1, l.rstrip()[:130])
