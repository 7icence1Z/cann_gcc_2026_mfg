import io, hashlib
a = io.open(r"ops\radius\v504-f2bucket\op_kernel\radius.cpp", encoding="utf-8", newline="").read()
b = io.open(r"ops\radius\v504-f2count\op_kernel\radius.cpp", encoding="utf-8", newline="").read()
la, lb = a.split("\n"), b.split("\n")
print("bucket md5", hashlib.md5(a.encode()).hexdigest().upper(), len(a.encode()), "B")
print("count  md5", hashlib.md5(b.encode()).hexdigest().upper(), len(b.encode()), "B")
print("lines", len(la), len(lb))
d = [(i+1, x.strip()[:60], y.strip()[:60]) for i, (x, y) in enumerate(zip(la, lb)) if x != y]
print("diff lines:", len(d))
for t in d[:5]: print("  L%d  A=%r  B=%r" % t)
