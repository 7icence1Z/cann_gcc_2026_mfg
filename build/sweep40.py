import io, re
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
for m in re.finditer(r"^.*\bwin\s*=\s*\d.*$", s, re.M):
    print(m.group(0).strip()[:150])
print("---- win == 用法")
for m in re.finditer(r"^.*win\s*==.*$", s, re.M):
    print(m.group(0).strip()[:150])
print("---- openr/closed")
for m in re.finditer(r"^.*(openr|closed|right).*$", s, re.M):
    print(m.group(0).strip()[:150])
