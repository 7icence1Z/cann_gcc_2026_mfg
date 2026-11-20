import json, io, sys
p = "data/prob_6af1ca066bd0f9be379a6c84.json"
d = json.load(io.open(p, encoding="utf-8"))
print("KEYS:", list(d.keys()))
for k, v in d.items():
    if k in ("desc",): continue
    s = str(v)
    print("%-22s %s" % (k, s[:300]))
print("="*70)
desc = d["desc"]
print("DESC chars:", len(desc), " lines:", len(desc.splitlines()))
io.open("build/desc_radius.txt", "w", encoding="utf-8", newline="\n").write(desc)
for i, l in enumerate(desc.splitlines(), 1):
    print("%3d| %s" % (i, l))
