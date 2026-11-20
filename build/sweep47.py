import io, os, re
for d in ["v49-yptrwin", "v50-yptrwin-skip", "v53-tailwin", "v72-probefilled", "v76-fillcount", "v77-hitcount"]:
    p = "ops/radius/%s/NOTES.md" % d
    if not os.path.exists(p): print(d, "no notes"); continue
    L = io.open(p, encoding="utf-8").read().splitlines()
    head = " / ".join(l.strip("# ").strip() for l in L[:1])
    hits = [l for l in L if re.search(r"0\.\d|Pass|读数|真机", l)]
    print("###", d, "|", head[:90])
    for h in hits[:4]:
        print("   ", h[:160])
