import io, re
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
L = s.splitlines()
for n, l in enumerate(L, 1):
    if re.search(r"pxwin|bb\b|ljy|qcap|rmlocal|ring|selfpair", l):
        print(f"{n}: {l[:150]}")
