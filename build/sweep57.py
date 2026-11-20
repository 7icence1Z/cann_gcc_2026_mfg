import io, os
p = "tools/radius_hostsim.py"
t = io.open(p, encoding="utf-8").read()
old = "if (cnt == c.K) break;"
n = t.count(old)
print("left occurrences:", n)
if n == 1:
    t = t.replace(old, "if (cnt >= (capf ? ((c.K * 456 + 500) / 1000) : c.K)) break;", 1)
    io.open(p, "w", encoding="utf-8", newline="\n").write(t)
    print("patched, size", os.path.getsize(p))
