import io
raw = io.open("build/v152_gate.log", "rb").read()
txt = raw.decode("utf-16", "replace") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "replace")
L = txt.splitlines()
print("lines:", len(L))
for l in L[:6]: print("H|", l[:150])
print("...")
for l in [x for x in L if "error" in x.lower()][:8]: print("E|", l[:170])
