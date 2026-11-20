import io, re
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n, l in enumerate(s, 1):
    if "G_POLICY" in l:
        print(f"{n}: {l[:190]}")
