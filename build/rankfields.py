import json, io, glob
d = json.load(io.open("data/rank_6af1ca066bd0f9be379a6c84.json", encoding="utf-8"))
print("top keys:", list(d.keys())[:12] if isinstance(d, dict) else type(d))
rows = d.get("rows") if isinstance(d, dict) else d
print("rows:", len(rows))
mine = [r for r in rows if "7icence" in json.dumps(r, ensure_ascii=False) or "2171747341" in json.dumps(r)]
print("mine:", len(mine))
r0 = rows[0]
print("\nrow0 keys:", list(r0.keys()))
print(json.dumps(r0, ensure_ascii=False)[:1500])
