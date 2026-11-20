import io
s = io.open("docs/golden-recon.md", encoding="utf-8").read()
print("chars", len(s), "lines", len(s.splitlines()))
L = s.splitlines()
for i, l in enumerate(L[:120], 1):
    print("%3d| %s" % (i, l))
