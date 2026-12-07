import json, os
DS = r"D:\cann_gcc_2026_mfg\build\gitcodemine\ds"

for fn in ["cannjudge_problems_full.json", "unique_problems.json"]:
    j = json.load(open(os.path.join(DS, fn), encoding="utf-8"))
    print("#" * 20, fn)
    for rec in j:
        s = json.dumps(rec, ensure_ascii=False).lower()
        if "radius" in s:
            print("-" * 60)
            print(json.dumps(rec, ensure_ascii=False, indent=1)[:6000])
