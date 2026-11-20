import io
L = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
print("274:", L[273])
for n, l in enumerate(L, 1):
    if "G_SEG" in l and "=" in l and "G_SEG ?" not in l:
        print(f"{n}: {l.strip()[:130]}")
