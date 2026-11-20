import json, io
d = json.load(io.open("data/problems_of_contest.json", encoding="utf-8"))
def walk(o, depth=0):
    pass
items = d if isinstance(d, list) else d.get("data") or d.get("problems") or []
for it in items[:20]:
    if isinstance(it, dict):
        tid = str(it.get("taskId") or it.get("_id") or it.get("id"))
        name = it.get("name") or it.get("title")
        print(tid, "|", name, "|", {k: it[k] for k in ("ranking_testcase_count","iterations") if k in it})
