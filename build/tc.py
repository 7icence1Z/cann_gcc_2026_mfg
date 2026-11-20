import json, io
d = json.load(io.open("data/rank_6af1ca066bd0f9be379a6c84.json", encoding="utf-8"))
tc = d["testcases"]
print("testcases count:", len(tc))
print(json.dumps(tc[0], ensure_ascii=False)[:1200])
print("---- 全部 testcase 的键 ----")
ks = set()
for t in tc: ks |= set(t.keys())
print(sorted(ks))
for t in tc:
    print({k: t[k] for k in ("_id","ID","name","index","case_index","input_shapes","shapes") if k in t})
