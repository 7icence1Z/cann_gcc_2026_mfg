import csv, io, os, statistics as st, sys
D = r"build\v414_faith"
def load(d, ds, tag):
    p = os.path.join(D, d, "timing_%s_%s.csv" % (ds, tag))
    a = {}
    with io.open(p, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            a.setdefault(r["arm"], []).append(float(r["us"]))
    return a
def stat(a):
    out = {}
    for k, v in a.items():
        n = len(v) // 60
        rmed = [st.median(v[i*60:(i+1)*60]) for i in range(n)]
        out[k] = (st.median(v), st.pstdev(rmed), len(v))
    return out
for run in sys.argv[1:]:
    print("=== " + run)
    for ds in ("c4", "c5"):
        for tag in ("r0002", "r0020"):
            a = load(run, ds, tag)
            s = stat(a)
            base = s["A"][0]
            line = "%s %-6s A=%8.3f" % (ds, tag, base)
            for arm in "ABCDEF":
                if arm not in s: continue
                m, sd, n = s[arm]
                line += "  %s=%6.4f+/-%.4f" % (arm, m / base, sd / base / (10 ** 0.5))
            print(line)
            if all(k in s for k in "ABEF"):
                per = [(s[k][0] - base) for k in "BEF"]
                print("      dCS " + "  ".join(
                    "%d: %+7.2fus (%.2f/line)" % (c, d, d / c)
                    for c, d in zip((1, 2, 4), per)))
