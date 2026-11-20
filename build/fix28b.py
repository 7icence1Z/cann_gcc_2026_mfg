import io
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
a = "G_POLICY == 21"
assert s.count(a) >= 1, s.count(a)
s = s.replace(a, "G_POLICY == 21 || G_POLICY == 28", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("whitelist patched")
