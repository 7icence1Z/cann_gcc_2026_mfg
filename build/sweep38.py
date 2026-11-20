import io, re
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
for m in re.finditer(r"^.*\b(bx|by)\s*=.*$", s, re.M):
    print(m.group(0).strip()[:130])
print("----");
for m in re.finditer(r"^.*c\.ign.*$", s, re.M):
    print(m.group(0).strip()[:130])
