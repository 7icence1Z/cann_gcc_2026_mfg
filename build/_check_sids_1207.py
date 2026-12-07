import pathlib, re, sys
sys.path.insert(0, "tools")
import cannjudge as cj

sids = {}
for p in pathlib.Path("build").glob("*263*"):
    if p.is_file():
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for m in re.findall(r"6b15[0-9a-f]{20}", txt):
            sids.setdefault(m, []).append(p.name)
for p in pathlib.Path("build").glob("*264*"):
    if p.is_file():
        txt = p.read_text(encoding="utf-8", errors="ignore")
        for m in re.findall(r"6b15[0-9a-f]{20}", txt):
            sids.setdefault(m, []).append(p.name)
for p in pathlib.Path("devlab_tmp").glob("v26*/*.md"):
    txt = p.read_text(encoding="utf-8", errors="ignore")
    for m in re.findall(r"6b15[0-9a-f]{20}", txt):
        sids.setdefault(m, []).append(str(p.parent.name))

rows = []
for sid, refs in sids.items():
    r = cj.request("GET", "/api/submissions/" + sid)
    d = r.get("data", r)
    res = d.get("result") or []
    precs = [tc.get("precision_ratio") for tc in res[:8]]
    ct = (d.get("create_time") or "")[:19]
    st = str(d.get("status"))
    rows.append((ct, sid, st, precs, sorted(set(refs))[:4]))

for ct, sid, st, precs, refs in sorted(rows):
    print(f"{ct} {sid} {st:14s} precs={precs} refs={refs}")
