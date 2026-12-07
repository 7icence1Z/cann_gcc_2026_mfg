"""Rank Codex's device A/B medians: each variant vs v735 on the same source run.

cloud-medians.tsv columns: source, fixture, radius, variant, median_runs,
mean_of_medians_us, individual_medians_us
"""
import collections
import pathlib

rows = []
path = pathlib.Path("2_roxy/cloud24_accel/cloud-medians.tsv")
for line in path.read_text(encoding="utf-8").splitlines()[1:]:
    f = line.split("\t")
    if len(f) < 6:
        continue
    source, fixture, radius, variant, runs, mean = f[:6]
    try:
        rows.append(dict(source=source, fixture=fixture, r=float(radius),
                         variant=variant, mean=float(mean), runs=int(runs)))
    except ValueError:
        continue

print(f"rows={len(rows)} variants={len({r['variant'] for r in rows})} "
      f"fixtures={sorted({r['fixture'] for r in rows})}")

# baseline = v735 within the same source file
base = {}
for r in rows:
    if r["variant"].startswith("v735"):
        base[(r["source"], r["fixture"], r["r"])] = r["mean"]

pairs = collections.defaultdict(list)   # variant -> list of (fixture,r,speedup)
for r in rows:
    if r["variant"].startswith("v735"):
        continue
    b = base.get((r["source"], r["fixture"], r["r"]))
    if b:
        pairs[r["variant"]].append((r["source"], r["fixture"], r["r"], b / r["mean"], r["mean"], b))

rank = []
for v, lst in pairs.items():
    sp = [x[3] for x in lst]
    rank.append((min(sp), sum(sp) / len(sp), len(sp), v, lst))
rank.sort(reverse=True)

print("\n=== variants ranked by WORST speedup vs v735 (same source) ===")
print(f"{'min':>6} {'mean':>6} {'n':>3}  variant")
for mn, mean, n, v, lst in rank:
    print(f"{mn:6.2f} {mean:6.2f} {n:3d}  {v}")

print("\n=== detail for the top 8 (min speedup >= 1.0) ===")
for mn, mean, n, v, lst in rank[:8]:
    print(f"\n{v}  min={mn:.2f} mean={mean:.2f} n={n}")
    for source, fixture, r, sp, us, b in sorted(lst, key=lambda t: (t[1], t[2])):
        print(f"   {fixture} r={r:<5} {us:8.1f} us vs v735 {b:8.1f} us  x{sp:.2f}   [{source[:28]}]")
