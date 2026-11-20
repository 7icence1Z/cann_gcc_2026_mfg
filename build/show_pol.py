import io, re
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
pats = set(re.findall(r"pol(?:icy)?_?name?\)?\s*==\s*'([a-zA-Z0-9_]+)'", s))
pats |= set(re.findall(r"POLICY\s*==\s*'([a-zA-Z0-9_]+)'", s))
pats |= set(re.findall(r"pol\s*==\s*'([a-zA-Z0-9_]+)'", s))
print("policy 分支取值:", sorted(pats))
print()
for m in re.finditer(r"^.*(?:def |if ).*(?:pol|POLICY).*$", s, re.M):
    t = m.group(0).strip()
    if len(t) < 120 and ("==" in t or "def" in t):
        print("  " + t)
