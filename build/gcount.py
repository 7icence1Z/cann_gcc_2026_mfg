import io, os, re
pats = ["16 炮", "16炮", "34 炮", "34炮", "剩余额度 34", "17 炮", "33 炮"]
for root, dirs, files in os.walk("."):
    dirs[:] = [d for d in dirs if d not in (".git","build","node_modules",".secret","refs")]
    for f in files:
        if not f.endswith((".md",)): continue
        p = os.path.join(root, f)
        try: t = io.open(p, encoding="utf-8").read()
        except Exception: continue
        hits = []
        for i, l in enumerate(t.splitlines(), 1):
            if any(x in l for x in pats) and "LEDGER" not in p:
                hits.append((i, l.strip()[:160]))
        if hits:
            print("==", p)
            for i, l in hits[:6]: print("  %4d| %s" % (i, l))
