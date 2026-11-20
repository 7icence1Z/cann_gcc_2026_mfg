import io
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n in range(138, 200):
    print(f"{n+1}: {s[n]}")
