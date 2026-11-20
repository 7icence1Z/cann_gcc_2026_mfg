import io
L = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n in range(548, 600):
    if n < len(L): print(n+1, L[n].rstrip()[:118])
