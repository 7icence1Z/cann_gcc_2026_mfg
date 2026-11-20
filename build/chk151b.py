import io
h = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n in range(626, 636):
    if n < len(h): print(n+1, repr(h[n][:200]))
