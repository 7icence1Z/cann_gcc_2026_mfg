import io
L = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n, l in enumerate(L, 1):
    if " rm" in l or "rm &&" in l or "rm)" in l:
        print(f"{n}: {l[:160]}")
