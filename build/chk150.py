import io
raw = io.open("build/v150_gate.log", "rb").read()
txt = raw.decode("utf-16", "replace") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "replace")
L = txt.splitlines()
f = [l for l in L if "FAIL" in l]
print("FAIL lines:", len(f))
for l in f[:3]: print("  ", l.strip()[:130])
print("tail:", [x.strip()[:70] for x in L[-2:]])
