import json, io
p = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL\docs_analysis.jsonl"
rows = [json.loads(l) for l in io.open(p, encoding='utf-8', errors='replace') if l.strip()]
print("N=", len(rows))
out = []
for d in rows:
    out.append((d.get('doc_no') if isinstance(d.get('doc_no'), int) else -1,
                str(d.get('file')), str(d.get('operator')), str(d.get('team')),
                str(d.get('season')), d.get('lines') or 0, str(d.get('category'))))
for t in sorted(out, key=lambda x: x[0]):
    print("%3d | %-44s | op=%-16s | team=%-12s | %s | %5d | %s" % t)
