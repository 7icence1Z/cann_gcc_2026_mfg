import io
P = r"build\c4ovh_REPORT.md"
t = io.open(P, encoding="utf-8", newline="").read()
L = t.split("\n")
print("=== 章节 ===")
for i, s in enumerate(L, 1):
    if s.startswith("#"):
        print("%4d | %s" % (i, s[:130]))
print()
print("=== 前 46 行 ===")
for i in range(1, min(47, len(L)+1)):
    print("%4d | %s" % (i, L[i-1].rstrip()[:172]))
