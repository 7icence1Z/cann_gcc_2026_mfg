# -*- coding: utf-8 -*-
import io

s = io.open("build/_fire529.ps1", encoding="utf-8").read()
assert s.count("v529-nodupallhit") == 2, s.count("v529-nodupallhit")
s2 = s.replace("v529-nodupallhit", "v530-allhit511")
assert "05:33:30" in s2 and s2.count("v530-allhit511") == 2
io.open("build/_fire530.ps1", "w", encoding="utf-8", newline="\n").write(s2)
print("written")
