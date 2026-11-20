import io, sys, json

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

d = json.load(open("build/goldenheist/raw/t_01.bin", encoding="utf-8"))
print("top keys:", list(d.keys()), "data keys:", list(d["data"].keys()))
for f in d["data"]["files"]:
    print(f"  {len(f.get('content','')):6d}  {f.get('path')}")
print("--- contest all_versions ---")
arr = json.load(open("build/goldenheist/raw/t_02.bin", encoding="utf-8"))
print("n problems:", len(arr))
ks = set()
for o in arr:
    ks |= set(o.keys())
print("union keys:", sorted(ks))
for o in arr:
    if o.get("name") == "radius":
        print("RADIUS:", json.dumps(o, ensure_ascii=False)[:1500])
