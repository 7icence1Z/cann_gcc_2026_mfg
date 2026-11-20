import io, glob, os
d = sorted(glob.glob("ops/radius/v22*") + glob.glob("ops/radius/v115*"))
print(d)
for x in d:
    k = os.path.join(x, "op_kernel", "radius.cpp")
    if os.path.exists(k):
        t = io.open(k, encoding="utf-8").read()
        print("==", x, os.path.getsize(k), "B  ignSame\u884c:", [l.strip()[:90] for l in t.splitlines() if "args_.ignSame" in l or "args_.seg" in l])
