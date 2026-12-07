import io, sys, re
sys.stdout.reconfigure(encoding="utf-8")
t = io.open(r"ops/radius/v1390-rowwide/NOTES.md", encoding="utf-8").read()
L = t.split("\n")
i = None
for j, l in enumerate(L):
    if re.match(r"^#+\s*[⑧8]", l.strip()) or "⑧" in l[:6]:
        i = j
        break
print("start", i)
print("\n".join(L[i:i + 22]))
