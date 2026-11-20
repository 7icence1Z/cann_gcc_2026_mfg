import io
L = io.open("build/v148_gate.log", encoding="utf-16", errors="replace").read().splitlines() if False else io.open("build/v148_gate.log", encoding="utf-8", errors="replace").read().splitlines()
n = sum(1 for l in L if "FAIL" in l)
print("FAIL lines:", n)
print("tail:", " | ".join(x.strip()[:90] for x in L[-2:]))
