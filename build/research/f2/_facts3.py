import io, os, hashlib
files = [r"op_host\radius.cpp", r"op_kernel\radius_tiling.h", r"op_kernel\tiling_key_radius.h"]
pk = ["v468-mixaiv", "v504-f2bucket", "v504-f2count"]
for f in files:
    row = []
    for p in pk:
        q = os.path.join("ops", "radius", p, f)
        row.append(hashlib.md5(io.open(q, "rb").read()).hexdigest().upper()[:12] if os.path.exists(q) else "MISSING")
    print("%-32s %s" % (f, "  ".join(row)))
print()
print("同上三列相等 ⇒ host / tiling 头零改动（唯一变量只在内核 .cpp）")
