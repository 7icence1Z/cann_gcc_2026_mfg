import io
raw = io.open("build/v150_gate.log", "rb").read()
txt = raw.decode("utf-16", "replace") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "replace")
L = txt.splitlines()
for l in L[-22:]: print(l.rstrip()[:150])
