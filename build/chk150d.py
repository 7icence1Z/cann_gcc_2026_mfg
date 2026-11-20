import io
raw = io.open("build/v150_gate2.log", "rb").read()
txt = raw.decode("utf-16", "replace") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "replace")
L = txt.splitlines()
print("v150 gate2: FAIL lines =", sum(1 for l in L if "FAIL" in l), "| cases =", sum(1 for l in L if l.startswith("CASE")))
print("tail:", [x.strip()[:60] for x in L[-2:]])
