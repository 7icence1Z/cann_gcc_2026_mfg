# -*- coding: utf-8 -*-
"""只读抓 cann.aw4w.com 的 radius 榜单快照，导出逐队逐用例耗时分布（只写自己的产物目录）。"""
import json, io, os, time, urllib.request, urllib.error

BASE = "https://cann.aw4w.com/api"
import sys
MON = sys.argv[1] if len(sys.argv) > 1 else "b5e16059-73cf-494b-bfa6-17a87472d9ea"   # radius
TAG = sys.argv[2] if len(sys.argv) > 2 else "radius"
UA = "Mozilla/5.0 (compatible; cann-lab-recon/1.0)"
OUT = r"build/research/web-recon"
os.makedirs(OUT, exist_ok=True)


def get_json(url, retries=3, timeout=60):
    last = None
    for i in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError("GET %s failed: %s" % (url, last))


h = get_json("%s/monitors/%s/history" % (BASE, MON))
snaps = h.get("snapshots", [])
print("snapshots in page1:", len(snaps), "next:", h.get("nextCursor"))
if not snaps:
    raise SystemExit("no snapshots")
s0 = snaps[0]
tcs = s0["testcases"]
labels = [t.get("label") or ("TP%d" % (i + 1)) for i, t in enumerate(tcs)]
ids = [t["id"] for t in tcs]
tbest = [t.get("tbest") for t in tcs]
rows = [r for r in s0.get("rows", []) if r.get("status") == "Pass"]
print("capturedAt:", s0["capturedAt"], "rows:", len(rows))

lines = []
lines.append("快照 capturedAt=%d 用例=%s" % (s0["capturedAt"], labels))
lines.append("tbest = %s" % [round(x, 3) if x else x for x in tbest])
lines.append("")
# 每个用例：按耗时升序的榜面
for j, lb in enumerate(labels):
    arr = []
    for r in rows:
        v = (r.get("times") or {}).get(ids[j])
        if v and v > 0:
            arr.append((v, r.get("name"), r.get("score")))
    arr.sort()
    lines.append("### %s  tbest=%.3f µs  上榜 %d 队" % (lb, tbest[j] or -1, len(arr)))
    for k, (v, nm, sc) in enumerate(arr[:12]):
        ratio = (v / tbest[j]) if tbest[j] else 0
        lines.append("   %2d) %10.3f µs  x%.2f  %s (总均分 %.2f)" % (k + 1, v, ratio, nm, sc or 0))
    lines.append("")

# 全表：每队逐用例
lines.append("### 全表（按总均分降序，µs）")
lines.append("%-28s %7s " % ("team", "score") + " ".join("%9s" % l for l in labels))
rows.sort(key=lambda r: -(r.get("score") or 0))
for r in rows:
    tt = [(r.get("times") or {}).get(i) for i in ids]
    lines.append("%-28s %7.2f " % ((r.get("name") or "")[:26], r.get("score") or 0) +
                 " ".join(("%9.1f" % v if v else "        -") for v in tt))

with io.open(os.path.join(OUT, "board_%s.txt" % TAG), "w", encoding="utf-8", newline="\n") as g:
    g.write("\n".join(lines) + "\n")
with io.open(os.path.join(OUT, "board_%s_snapshot.json" % TAG), "w", encoding="utf-8", newline="\n") as g:
    json.dump(s0, g, ensure_ascii=False)
print("ok, wrote board_radius.txt")
