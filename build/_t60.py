# -*- coding: utf-8 -*-
import io, os, hashlib
for p in ["v2345-veccost", "v2352-msinter", "v2358-s8", "v2322-c4-nosp"]:
    d = os.path.join(r"ops\radius", p)
    print("=" * 100)
    print("### " + p)
    nt = os.path.join(d, "NOTES.md")
    if not os.path.exists(nt):
        print("  (no NOTES.md)")
        continue
    t = io.open(nt, encoding="utf-8", newline="").read().split("\n")
    print("  NOTES %d 行 / %d B" % (len(t), os.path.getsize(nt)))
    n = 0
    for x in t:
        s = x.rstrip()
        if not s.strip():
            continue
        print("   " + s[:168])
        n += 1
        if n >= 26:
            print("   …")
            break
    k = os.path.join(d, "op_kernel", "radius.cpp")
    if os.path.exists(k):
        b = io.open(k, "rb").read()
        print("  kernel %d B / md5 %s" % (len(b), hashlib.md5(b).hexdigest()))
