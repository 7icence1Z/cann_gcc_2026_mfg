import sys, pathlib, re
sys.path.insert(0, "tools")
import cannjudge as cj

# Find all sids in devlab_tmp or build
sids = []
for p in sorted(pathlib.Path("devlab_tmp").glob("v26*")):
    for f in p.glob("*"):
        if f.is_file() and f.suffix in (".md", ".txt", ".log", ".json"):
            txt = f.read_text(encoding="utf-8", errors="ignore")
            for m in re.findall(r"6b1[0-9a-f]{21}", txt):
                sids.append((p.name, m))

for p in [pathlib.Path("build/P0_MECE_MATRIX_1207.md"), pathlib.Path("build/RADIUS_HIDDEN_WA_1206.md"), pathlib.Path("build/fire_v2633_1206.py")]:
    if p.exists():
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for m in re.findall(r"(v26\d+\S*).*?(6b1[0-9a-f]{21})", txt):
            sids.append((m[0], m[1]))

seen = set()
uniq = []
for name, sid in sids:
    if sid not in seen:
        seen.add(sid)
        uniq.append((name, sid))

print(f"Found {len(uniq)} unique sids:")
for name, sid in uniq:
    try:
        r = cj.request("GET", "/api/submissions/" + sid)
    except Exception as e:
        print(f"  {name:28s} {sid} ERR: {e}")
        continue
    res = r.get("result") or []
    st = r.get("status")
    cstr = " ".join(f"c{i+1}:{c.get('precision_ratio')}" for i, c in enumerate(res[:8]) if c.get("time") is not None)
    print(f"  {name:28s} {sid} {st:14s} | {cstr}")
