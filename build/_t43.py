import io, os
for p in (r"build\shots_pending.tsv", r"build\shotlog.tsv"):
    if not os.path.exists(p):
        print("%s 不存在" % p); continue
    t = io.open(p, encoding="utf-8", newline="").read().rstrip("\n").split("\n")
    print("=== %s  %d 行 ===" % (p, len(t)))
    for ln in t[-6:]:
        print("   " + ln[:150])
    print()
