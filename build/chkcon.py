import io
s = io.open("ops/radius/CONTRACT.md", encoding="utf-8").read()
for tag in ["与 golden 实测冲突", "实测：批内形式 0.70", "## 7.", "## 8.", "## 9.", "§9"]:
    print("%-22s %d" % (tag, s.count(tag)))
print("--- headings ---")
for l in s.splitlines():
    if l.startswith("## "): print("  ", l)
