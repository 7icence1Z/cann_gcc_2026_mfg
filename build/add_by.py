import io
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
if "BYMODE" not in s:
    old = "    bxmode = os.environ.get('RADIUS_BXMODE', '').lower() in ('1', 'true', 'yes')"
    assert s.count(old) == 1, s.count(old)
    add = old + "\n    bymode = os.environ.get('RADIUS_BYMODE', '').lower() in ('1', 'true', 'yes')   # [v151] a.seg = (by > 1)"
    s = s.replace(old, add, 1)
    old2 = "        if bxmode: a.seg = (a.bx > 1)"
    assert s.count(old2) == 1, s.count(old2)
    s = s.replace(old2, old2 + "\n        if bymode: a.seg = (a.by > 1)", 1)
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)
    print("BYMODE added")
else:
    print("BYMODE present")
