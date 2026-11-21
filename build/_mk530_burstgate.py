# -*- coding: utf-8 -*-
import io

s = io.open("build/_run_v372_burst.py", encoding="utf-8").read()
old = "'v372-burstsink'"
assert s.count(old) == 1, s.count(old)
s2 = s.replace(old, "'v530-allhit511'")
io.open("build/_run_v530_burst.py", "w", encoding="utf-8", newline="\n").write(s2)
print("written", len(s2))
