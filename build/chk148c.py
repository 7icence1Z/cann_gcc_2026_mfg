import io, re
raw = io.open("build/v148_gate.log", "rb").read()
try:
    txt = raw.decode("utf-16")
except Exception:
    txt = raw.decode("utf-8", "replace")
L = txt.splitlines()
f = [l for l in L if "FAIL" in l]
print("FAIL lines:", len(f))
bs = set()
for l in f:
    m = re.search(r"B=(\d+)", l)
    if m: bs.add(int(m.group(1)))
print("B values in FAILs:", sorted(bs))
print("compile err:", any("编译失败" in l for l in L))
for l in f[:2]: print("  ", l.strip()[:110])
print("tail:", [x.strip()[:80] for x in L[-2:]])
