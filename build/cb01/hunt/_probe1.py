import json, io, sys, re
p = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL\docs_analysis.jsonl"
rows = []
with io.open(p, encoding='utf-8', errors='replace') as f:
    for i, line in enumerate(f):
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception as e:
            print("BADLINE", i, e); continue
        rows.append(d)
print("N=", len(rows))
print("KEYS=", sorted(rows[0].keys()))
for k in sorted(rows[0].keys()):
    v = rows[0][k]
    s = v if isinstance(v, str) else repr(v)
    print("  ", k, "->", type(v).__name__, len(s), repr(s[:160]))
