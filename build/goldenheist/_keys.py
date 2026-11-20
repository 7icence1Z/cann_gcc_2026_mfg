import io, sys, json, glob
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
keys = {}
files = sorted(glob.glob("build/api/p_api_submissions_6a*.json")) + [
    "build/goldenheist/raw/p1_1.bin", "build/goldenheist/raw/re_1.bin"]
for p in files:
    try:
        d = json.load(open(p, encoding="utf-8-sig"))
    except Exception as e:
        continue
    if not isinstance(d, dict):
        continue
    for it in d.get("result") or []:
        for k in it:
            keys.setdefault(k, 0)
            keys[k] += 1
print("result item 字段全集（跨", len(files), "份提交）:")
for k, v in sorted(keys.items(), key=lambda kv: -kv[1]):
    print(f"  {k:18s} {v}")
