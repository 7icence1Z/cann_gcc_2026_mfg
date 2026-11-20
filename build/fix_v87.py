import io
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
old = "if (qcap && i >= c.N)"
assert s.count(old) == 1
s = s.replace(old, "if (qcap && bx > 1 && i >= c.N)", 1)   # 与 kernel 的 a.seg = (bx>1) 派发一致
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
