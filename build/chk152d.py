import io
L = io.open("tools/radius_hostsim.py", encoding="utf-8").read().split("\n")
for n in range(204, 226):
    print(n+1, L[n].rstrip()[:120])
