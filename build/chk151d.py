import io
raw = io.open("build/v151_gate2.log", "rb").read()
txt = raw.decode("utf-16", "replace") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "replace")
L = txt.splitlines()
print("mode:", L[0][:80] if L else "")
print("FAIL:", sum(1 for l in L if "FAIL" in l), "| PASS:", sum(1 for l in L if "PASS" in l))
for l in [x for x in L if "FAIL" in x][:3]: print("  ", l.strip()[:130])
