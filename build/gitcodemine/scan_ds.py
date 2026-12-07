import json, re, os
DS = r"D:\cann_gcc_2026_mfg\build\gitcodemine\ds"

for fn in ["cannjudge_problems_full.json", "unique_problems.json", "cann_bench_operators.json"]:
    p = os.path.join(DS, fn)
    try:
        j = json.load(open(p, encoding="utf-8"))
    except Exception as e:
        print(fn, "LOADFAIL", e); continue
    s = json.dumps(j, ensure_ascii=False)
    print("==", fn, "type", type(j).__name__, "len", len(j) if hasattr(j,'__len__') else '?', "radius-hits", s.lower().count("radius"))

# drill into cannjudge_problems_full
p = os.path.join(DS, "cannjudge_problems_full.json")
j = json.load(open(p, encoding="utf-8"))
print("\nouter type", type(j).__name__)
if isinstance(j, dict):
    print("keys", list(j.keys())[:20])
    for k, v in j.items():
        print(" ", k, type(v).__name__, (len(v) if hasattr(v,'__len__') else ''))
