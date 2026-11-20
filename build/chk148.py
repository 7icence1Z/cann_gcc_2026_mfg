import io, re
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
m = re.search(r"polict|policy", s)
d = re.findall(r"\{\s*'([a-z0-9]+)':\s*(\d+)", s)
print("policy dict:", d)
L = io.open("ops/radius/v148-pyslice/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n, ln in enumerate(L):
    if "ignSame &&" in ln or "j == i" in ln or "yb)" in ln:
        print(n+1, ln.strip()[:100])
