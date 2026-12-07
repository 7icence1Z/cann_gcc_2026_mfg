import io, re
L = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
hits = []
for i, s in enumerate(L, 1):
    if re.search(r"\.(GetValue|SetValue)\s*\(", s):
        hits.append((i, s.rstrip()))
print("总共 %d 处 GetValue/SetValue" % len(hits))
print()
for i, s in hits:
    print("%4d | %s" % (i, s.strip()[:174]))
