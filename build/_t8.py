import io, re
P = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
for i, l in enumerate(L, 1):
    if re.search(r"RadiusRunRange\s*[(<]", l) or re.search(r"\ba0\s*,\s*b0\s*,\s*a1\s*,\s*b1", l):
        print("%5d | %s" % (i, l.rstrip()[:175]))
print("\n=== box var decls (grep 'int64_t a0') ===")
for i, l in enumerate(L, 1):
    if re.search(r"(a0|b0|a1|b1)\s*=", l) and re.search(r"int64_t|const", l):
        print("%5d | %s" % (i, l.rstrip()[:175]))
