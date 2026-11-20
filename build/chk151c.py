import io
raw = io.open("build/v151_gate.log", "rb").read()
txt = raw.decode("utf-16", "replace") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "replace")
L = txt.splitlines()
print("lines:", len(L))
for l in L[-15:]: print(l.rstrip()[:150])
