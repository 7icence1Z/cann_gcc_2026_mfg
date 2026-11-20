import io, re
L = io.open("tools/radius_hostsim_vec.py", encoding="utf-8").read().splitlines()
print("LINES", len(L))
for n, l in enumerate(L, 1):
    if re.search(r"KERNEL\s*=|add_argument|argv", l):
        print(f"{n}: {l.strip()[:120]}")
