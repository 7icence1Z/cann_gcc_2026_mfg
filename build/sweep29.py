import io, re
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
lines = s.splitlines(True)
idx = [n for n, l in enumerate(lines) if "for (int64_t j = xb; j < xe; ++j)" in l]
print("命中行:", [n+1 for n in idx])
for n in idx:
    print(repr(lines[n]))
