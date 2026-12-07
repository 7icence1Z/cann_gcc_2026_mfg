import io, os, glob, re
for d in (r"ops\radius\v2347-lat4", r"ops\radius\v2346-vsprice", r"ops\radius\v2372-nkprobe"):
    if not os.path.isdir(d):
        print("%s  MISSING" % d); continue
    print("=" * 100)
    print(d)
    for f in sorted(os.listdir(d)):
        print("   %-22s %d B" % (f, os.path.getsize(os.path.join(d, f))))
    k = os.path.join(d, "op_kernel", "radius.cpp")
    if os.path.exists(k):
        L = io.open(k, encoding="utf-8", newline="").read().split("\n")
        base = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"
        B = io.open(base, encoding="utf-8", newline="").read().split("\n")
        print("   kernel %d lines (baseline %d)" % (len(L), len(B)))
        for i, s in enumerate(L, 1):
            if re.search(r"GetSystemCycle|AscendC::Get|Timestamp|clock|Cycle\b|g_lat|LAT", s):
                print("   %4d | %s" % (i, s.rstrip()[:168]))
