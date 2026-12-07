"""Which variants win on the SMALL fixtures (c1, c2, c3, c7, c8)?

Judge score sensitivity is ~450x higher per microsecond on the small cells than
on c4, so this table is the one that matters for ranking, not the c4/c5 one.
"""
import collections
import pathlib

rows = []
for line in pathlib.Path("2_roxy/cloud24_accel/cloud-medians.tsv").read_text(encoding="utf-8").splitlines()[1:]:
    f = line.split("\t")
    if len(f) < 6:
        continue
    try:
        rows.append(dict(source=f[0], fixture=f[1], r=float(f[2]), variant=f[3], mean=float(f[5])))
    except ValueError:
        continue

base = {(r["source"], r["fixture"], r["r"]): r["mean"] for r in rows if r["variant"].startswith("v735")}

by_fixture = collections.defaultdict(list)
for r in rows:
    if r["variant"].startswith("v735"):
        continue
    b = base.get((r["source"], r["fixture"], r["r"]))
    if b:
        by_fixture[r["fixture"]].append((b / r["mean"], r["mean"], b, r["variant"], r["r"], r["source"]))

SMALL = ["c1", "c2single", "c2batch", "c3", "c3f", "c3h", "c7", "c8single", "c8batch"]
print(f"{'fixture':10} {'r':6} {'best variant':22} {'best us':>9} {'v735 us':>9} {'speedup':>8}")
for fx in SMALL:
    lst = by_fixture.get(fx, [])
    if not lst:
        continue
    for radius in sorted({t[4] for t in lst}):
        sub = [t for t in lst if t[4] == radius]
        sub.sort(reverse=True)
        sp, us, b, v, rr, src = sub[0]
        if sp > 1.03:
            print(f"{fx:10} {radius:<6} {v:22} {us:9.2f} {b:9.2f} x{sp:6.2f}")
        else:
            print(f"{fx:10} {radius:<6} {'(nothing beats v735)':22} {'-':>9} {b:9.2f}   max x{sp:.2f}")

print("\n=== every measurement on c1/c3/c7-like fixtures ===")
for fx in ["c1", "c3", "c3f", "c3h", "c7", "c2single", "c2batch", "c8single", "c8batch"]:
    lst = sorted(by_fixture.get(fx, []), key=lambda t: (t[4], -t[0]))
    if not lst:
        continue
    print(f"\n-- {fx}")
    for sp, us, b, v, rr, src in lst:
        flag = "  <<<" if sp > 1.03 else ""
        print(f"   r={rr:<6} {v:22} {us:9.2f} vs {b:9.2f}  x{sp:5.2f}{flag}")
