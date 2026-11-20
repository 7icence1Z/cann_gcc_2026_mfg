import io, csv
rows = list(csv.DictReader(io.open("build/shotlog.tsv", encoding="utf-8"), delimiter="\t"))
print("台账总行数:", len(rows), "| 字段:", ",".join(rows[0].keys()))
bad = [r for r in rows if not (r.get("sid") or "").strip() or not (r.get("c1_prec") or "").strip() or not (r.get("c2_prec") or "").strip()]
print("三要素齐全:", len(rows) - len(bad), "/", len(rows))
for r in bad:
    print("   缺:", r.get("date"), r.get("variant"), "sid=%r c1=%r c2=%r" % (r.get("sid"), r.get("c1_prec"), r.get("c2_prec")))
