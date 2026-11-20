import io
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
old = "case 15: win = 1; rm = true; openr = true;"
assert s.count(old) == 1
s = s.replace(old, "case 15: win = 1; rm = c.ign; openr = true;", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("rm -> c.ign ok")
