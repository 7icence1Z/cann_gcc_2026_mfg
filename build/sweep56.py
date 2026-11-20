import io, re
L = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n, l in enumerate(L, 1):
    if re.search(r"c\.K\)|c\.K;|cnt\s*<|cnt\s*==|def ref|^def |jn\b", l):
        print(f"{n}: {l[:140]}")
