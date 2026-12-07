import io
P = r"build\v2324_bn40.py"
L = io.open(P, encoding="utf-8", newline="").read().split("\n")
for i, s in enumerate(L, 1):
    if any(k in s for k in ("case_of", "CASES", "import", "def ", "ab.", "radius")):
        print("%4d | %s" % (i, s.rstrip()[:170]))
