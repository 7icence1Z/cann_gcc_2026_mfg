import io, re
P = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
print("total lines:", len(L))
pats = [r"\bslots\b", r"RadiusCellRows", r"RadiusCellGroup", r"RadiusCellExact",
        r"\bm\s*<\s*512", r"512", r"ticket"]
for p in pats[:6]:
    hits = [(i, l.rstrip()) for i, l in enumerate(L, 1) if re.search(p, l)]
    print("\n===== /%s/  hits=%d" % (p, len(hits)))
    for i, l in hits[:22]:
        print("%5d | %s" % (i, l[:170]))
    if len(hits) > 22:
        print("   ... (+%d more)" % (len(hits) - 22))
