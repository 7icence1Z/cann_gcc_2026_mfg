# -*- coding: utf-8 -*-
"""v526 的装填脚本：06:34:00（距 v530@05:33:30 = 60 min 30 s）。"""
import io
import re

s = io.open("build/_fire530.ps1", encoding="utf-8").read()
assert s.count("v530-allhit511") == 2, s.count("v530-allhit511")
assert s.count("05:33:30") == 2, s.count("05:33:30")
s2 = s.replace("v530-allhit511", "v526-surowner").replace("05:33:30", "06:34:00")
s2 = re.sub(r"(?m)^# Target: .*$",
            "# Target: last real fire v530-allhit511 @ 05:33:30 + >= 60 min  => 06:34:00 (60 min 30 s).",
            s2, count=1)
io.open("build/_fire526.ps1", "w", encoding="utf-8", newline="\n").write(s2)
print("written _fire526.ps1")
for i, line in enumerate(s2.split("\n"), 1):
    if "Target:" in line or "v526-surowner" in line or "06:34:00" in line:
        print(i, line.strip())
