import io, csv
t = io.open("build/shotlog.tsv", encoding="utf-8").read().splitlines()
print("表头:", t[0])
for l in t[1:3]: print("样例行:", l)
rows = list(csv.DictReader(io.StringIO("\n".join(t)), delimiter="\t"))
K = list(rows[0].keys())
sid_k, c1_k, c2_k = K[2], K[3], K[4]
full = [r for r in rows if (r[sid_k] or "").strip() and (r[c1_k] or "").strip() and (r[c2_k] or "").strip()]
print("\n三要素齐全: %d / %d" % (len(full), len(rows)))
for r in rows:
    if r not in full:
        print("   缺:", r[K[1]], "| sid=%r c1=%r c2=%r" % (r[sid_k], r[c1_k], r[c2_k]))
