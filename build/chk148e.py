import io, re, collections
raw = io.open("build/v148_gate2.log", "rb").read()
txt = raw.decode("utf-16", "replace") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "replace")
L = txt.splitlines()
f = [l for l in L if "FAIL" in l]
cnt = collections.Counter()
for l in f:
    m = re.search(r"B=(\d+)", l); ig = re.search(r"ign=(\d)", l)
    if m: cnt[(int(m.group(1)), ig.group(1) if ig else "?")] += 1
print("FAIL by (B, ign):", dict(cnt))
for l in f[:3]: print("FULL:", l.strip())
