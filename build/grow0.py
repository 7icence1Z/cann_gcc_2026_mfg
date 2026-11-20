import io
L = io.open("ops/radius/LEDGER.md", encoding="utf-8").read().splitlines()
keys = ["2400", "row0", "v51", "v44", "hitprobe", "repeat"]
seen = set()
for i, l in enumerate(L, 1):
    if any(k in l for k in keys):
        if i in seen: continue
        print("%4d| %s" % (i, l.strip()[:240]))
