import io
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
old = "                    if (d2 <= r2) {\n                        if (rm &&"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "                    const float r2x = (hparith && c.fp16) ? ref_hr(r2) : r2;\n                    if (d2 <= r2x) {\n                        if (rm &&", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ref patched")
