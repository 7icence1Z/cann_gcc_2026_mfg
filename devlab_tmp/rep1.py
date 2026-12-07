import io
import sys

p = sys.argv[1]
old = sys.argv[2]
new = sys.argv[3]
s = io.open(p, encoding="utf-8", newline="").read()
if old not in s:
    print("MISS")
    sys.exit(1)
n = s.count(old)
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("ok", n)
