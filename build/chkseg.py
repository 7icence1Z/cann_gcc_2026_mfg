import io, glob, os
for d in sorted(glob.glob("ops/radius/v2[0-9]-*")) + sorted(glob.glob("ops/radius/v13[0-9]-*")) + sorted(glob.glob("ops/radius/v12[0-9]-*")):
    k = os.path.join(d, "op_kernel", "radius.cpp")
    if not os.path.exists(k): continue
    s = io.open(k, encoding="utf-8").read()
    seg = [l.strip()[:90] for l in s.splitlines() if "args_.seg" in l or "td_.seg" in l]
    win = [l.strip()[:90] for l in s.splitlines() if "px[b + 1]" in l or "px[b+1]" in l or "a.px[b]" in l]
    print(os.path.basename(d))
    for x in seg[:2]: print("   seg:", x)
    for x in win[:3]: print("   win:", x)
