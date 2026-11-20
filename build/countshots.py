import io, re, collections
s = io.open("ops/radius/SHOTS.md", encoding="utf-8").read()
rows = re.findall(r"\| (2026-11-1[67]T\d\d:\d\d:\d\d)\+08:00 \| `([^`]+)`", s)
print("SHOTS.md 行数 =", len(rows))
byday = collections.Counter(r[0][:10] for r in rows)
print("按日:", dict(byday))
today = [r for r in rows if r[0].startswith("2026-11-17")]
print("\n11-17 共", len(today), "炮")
for t, v in today:
    print("  ", t, v)
