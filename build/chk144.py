import io, re
L = io.open("build/v144_gate.log", encoding="utf-8", errors="replace").read().splitlines()
f = [l for l in L if "FAIL" in l]
print("FAIL lines:", len(f))
Bxx = set()
for l in f:
    m = re.search(r"B=(\d+)", l)
    if m: Bxx.add(int(m.group(1)))
print("batch counts appearing in FAILs:", sorted(Bxx))
got2 = sum(1 for l in f if "got -2" in l)
print("FAILs with got -2:", got2, "/", len(f))
print("sample:", f[0][:118] if f else "-")
