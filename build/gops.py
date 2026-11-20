import io
t = io.open("ops/README.md", encoding="utf-8").read().splitlines()
for i, l in enumerate(t, 1):
    if any(k in l for k in ["炮", "0.70", "闭合", "跨 batch", "后缀"]):
        print("%4d| %s" % (i, l.strip()[:200]))
