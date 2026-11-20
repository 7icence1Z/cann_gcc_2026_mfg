import io
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
assert "case 30:" not in s
old = "case 21: win = c.ign ? 1 : 0; rm = c.ign; break;"
assert s.count(old) == 1
s = s.replace(old, old + "\n    case 30: win = 1; rm = c.ign; break;   // [v151] seg \u4e3a\u771f\u5c31\u95ed\u5408\uff08\u65e0\u6761\u4ef6\uff09+\u5168\u5c40\u5254\u9664", 1)
s = s.replace("'closedg': 21", "'closedg': 21, 'closedby': 30", 1)
s = s.replace("G_POLICY == 21 || G_POLICY == 28 || G_POLICY == 29", "G_POLICY == 21 || G_POLICY == 28 || G_POLICY == 29 || G_POLICY == 30", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("policy 30 added")
