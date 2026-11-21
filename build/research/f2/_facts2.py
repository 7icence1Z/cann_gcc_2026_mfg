import io, os, hashlib, difflib
def info(p):
    b = io.open(p, "rb").read()
    return hashlib.md5(b).hexdigest().upper(), len(b)
for p in (r"ops\radius\v504-f2bucket\op_kernel\radius.cpp",
          r"ops\radius\v504-f2count\op_kernel\radius.cpp",
          r"ops\radius\v468-mixaiv\op_kernel\radius.cpp",
          r"ops\radius\v332-gridtile-fp32\op_kernel\radius.cpp"):
    if os.path.exists(p):
        m, n = info(p)
        print("%-50s %s %7d B" % (os.path.basename(os.path.dirname(os.path.dirname(p))), m, n))
    else:
        print(p, "MISSING")
a = io.open(r"ops\radius\v504-f2bucket\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
b = io.open(r"ops\radius\v504-f2count\op_kernel\radius.cpp", encoding="utf-8", newline="").read().split("\n")
d = [l for l in difflib.unified_diff(a, b, 'bucket', 'count', lineterm='', n=0)]
print("\nbucket vs count unified diff: %d 行" % len(d))
for l in d: print("  " + l[:110])
