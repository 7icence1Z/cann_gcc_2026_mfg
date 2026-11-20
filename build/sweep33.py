import io, re
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
for m in re.finditer(r"add_argument\(([^\n]{0,120})", s):
    print(m.group(1))
