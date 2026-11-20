import io
raw = io.open("build/v150_gate2.log", "rb").read()
txt = raw.decode("utf-16", "replace") if raw[:2] == b"\xff\xfe" else raw.decode("utf-8", "replace")
print(txt.splitlines()[0][:90] if txt.splitlines() else "")
