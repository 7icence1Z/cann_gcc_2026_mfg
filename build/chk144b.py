import io
L = io.open("build/v144_gate.log", encoding="utf-8", errors="replace").read().splitlines()
print("total lines:", len(L))
for l in L:
    t = l.strip()
    if not t.startswith("CASE") and t:
        print(t[:140])
