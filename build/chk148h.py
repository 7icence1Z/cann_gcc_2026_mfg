import io
raw = io.open("build/v148_gate3.log", "rb").read()
txt = raw.decode("utf-16", "replace") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "replace")
L = txt.splitlines()
print("FAIL lines:", sum(1 for l in L if "FAIL" in l))
print("tail:", [x.strip()[:70] for x in L[-3:]])
