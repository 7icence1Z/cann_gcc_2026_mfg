import io, os, hashlib
def info(p):
    b = io.open(p, "rb").read()
    return hashlib.md5(b).hexdigest().upper(), len(b), len(io.open(p, encoding="utf-8", newline="").read().split("\n"))
for p in (r"ops\radius\v504-f2bucket\op_kernel\radius.cpp",
          r"ops\radius\v504-f2count\op_kernel\radius.cpp",
          r"ops\radius\v468-mixaiv\op_kernel\radius.cpp",
          r"ops\radius\v332-gridtile-fp32\op_kernel\radius.cpp"):
    if os.path.exists(p):
        m, n, l = info(p)
        print("%-52s %s %7d B %5d 行" % (p, m, n, l))
    else:
        print(p, "MISSING")
print()
# 两包差异行
a = io.open(r"ops\radius\v504-f2bucket\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
b = io.open(r"ops\radius\v504-f2count\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
d = [(i+1, x.strip(), y.strip()) for i, (x, y) in enumerate(zip(a, b)) if x != y]
print("bucket vs count 不同行数:", len(d), "| 行数", len(a), len(b))
for i, x, y in d: print("  L%d\n    A: %s\n    B: %s" % (i, x, y))
