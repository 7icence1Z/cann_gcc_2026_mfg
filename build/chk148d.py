import io, re
raw = io.open("build/v148_gate2.log", "rb").read()
for enc in ("utf-16", "utf-8"):
    try:
        txt = raw.decode(enc); break
    except Exception: txt = raw.decode("utf-8", "replace")
L = txt.splitlines()
f = [l for l in L if "FAIL" in l]
print("pyslice-ref FAIL lines:", len(f))
bs = sorted({int(m.group(1)) for l in f for m in [re.search(r"B=(\d+)", l)] if m})
print("B values:", bs)
print("compile err:", any("编译失败" in l for l in L))
print("head:", [x.strip()[:60] for x in L[:2]])
for l in f[:2]: print("  ", l.strip()[:120])
