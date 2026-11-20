import io
for f in ["ops/radius/LEDGER.md", "ops/radius/SHOTS.md"]:
    try: s = io.open(f, encoding="utf-8").read()
    except Exception as e: print(f, e); continue
    L = s.splitlines()
    print("=====", f)
    for n, l in enumerate(L):
        if "v85" in l:
            print("%4d %s" % (n+1, l[:170]))
