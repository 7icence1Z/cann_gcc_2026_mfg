import json, io, pathlib
p = pathlib.Path("build/shots_cache.json")
d = json.loads(p.read_text(encoding="utf-8"))
key = "6affd1e285ad43bbe0d5e929"
rec = d.get(key) if isinstance(d, dict) else None
if rec is None and isinstance(d, dict):
    for k,v in d.items():
        if key in json.dumps(v, ensure_ascii=False): rec = v; print("found under", k); break
print(json.dumps(rec, ensure_ascii=False, indent=1)[:3000])
