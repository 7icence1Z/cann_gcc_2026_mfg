import io
lines = io.open(r"ops\radius\v373-ntab\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
for i, l in enumerate(lines):
    if "HardEvent::V_S" in l or "HardEvent::S_V" in l:
        print("%4d %s" % (i + 1, l.strip()[:100]))
