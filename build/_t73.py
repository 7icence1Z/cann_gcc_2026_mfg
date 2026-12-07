# -*- coding: utf-8 -*-
import io, os, re
for d in (r"ops\radius\v2337-shape-ruler-m", r"ops\radius\v2342-shape-ruler-n"):
    p = os.path.join(d, "NOTES.md")
    if not os.path.exists(p):
        print("缺 %s" % p); continue
    t = io.open(p, encoding="utf-8", newline="").read()
    print("=" * 70)
    print("%s  %d B" % (p, len(t.encode("utf-8"))))
    for i, ln in enumerate(t.split("\n"), 1):
        if re.search(r'\bc3\b|m\s*[=＝~≈]|346|每核', ln):
            print("%4d | %s" % (i, ln[:170]))
