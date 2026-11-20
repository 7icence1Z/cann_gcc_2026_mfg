import io
L = io.open("ops/radius/LEDGER.md", encoding="utf-8").read().splitlines()
keys = ["v117b", "0.955625", "27.86", "213", "17 炮", "16 炮", "炮数", "剩余"]
for i, l in enumerate(L, 1):
    if any(k in l for k in keys):
        print("%4d| %s" % (i, l.strip()[:220]))
