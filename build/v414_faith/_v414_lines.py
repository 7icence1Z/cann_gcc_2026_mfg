import io
p = r"build\v414_faith\radius_faith_b.cpp"
s = io.open(p, encoding="utf-8", newline="").read().split("\n")
for i, l in enumerate(s):
    t = l.strip()
    if ("v414-B" in t or "RadiusFaithRun" in t or "a.o1" in t
            or t.startswith("extern") or "GetBlockIdx" in t):
        print(i + 1, t[:110])
print("total", len(s))
