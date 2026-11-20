import io
raw = io.open("build/v152_gate2.log", "rb").read()
txt = raw.decode("utf-16", "replace") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "replace")
L = txt.splitlines()
print("mode:", L[0][:80] if L else "", "| FAIL:", sum(1 for l in L if "FAIL" in l))
for l in L[1:4]: print("  ", l.strip()[:150])
for l in [x for x in L if "FAIL" in x][:2]: print("F|", l.strip()[:150])
