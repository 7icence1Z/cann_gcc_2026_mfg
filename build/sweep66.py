import io
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n in (555, 574):
    print(f"L{n}: {s[n-1]}")
    print("---")
# \u627e\u751f\u6210 C++ \u65f6\u7528\u5230 pol \u7684\u5730\u65b9
import re
for n, l in enumerate(s, 1):
    if re.search(r"pol\b|POL\b|POLICY", l) and ("xe" in l or "jgn" in l or "ign" in l or "j ==" in l or "px" in l):
        print(f"{n}: {l[:170]}")
