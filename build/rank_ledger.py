import io, re
rows = []
for ln in io.open("build/shotlog.tsv", encoding="utf-8"):
    if ln.startswith("#") or not ln.strip(): continue
    f = ln.rstrip("\n").split("\t")
    if len(f) < 6: continue
    rows.append(f)
print("总行数:", len(rows))
def num(s):
    m = re.search(r"0\.\d+|1\.0|Pass", s)
    return m.group(0) if m else "-"
out = []
for f in rows:
    c1, c2 = f[3], f[4]
    p2 = None
    m = re.search(r"([01]\.\d+)", c2)
    if m: p2 = float(m.group(1))
    out.append((p2 if p2 is not None else -1.0, f[1], f[2][:26], num(c1), c2.strip()[:44]))
out.sort(reverse=True)
print("%-6s %-22s %-28s %s" % ("P2", "variant", "sid", "case1 | case2"))
for p2, v, sid, c1n, c2 in out:
    print("%-6s %-22s %-28s %-26s %s" % (("%.5f" % p2) if p2 >= 0 else "  -  ", v[:22], sid, c1n, c2))
