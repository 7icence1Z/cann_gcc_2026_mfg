# -*- coding: utf-8 -*-
"""A6: 分页拉 radius 全量 history（只读），存到 build/analysis/hist/。
不改 data/hist/ 下任何仓库文件。"""
import json, os, time, urllib.request, urllib.error

ROOT = r"D:\cann_gcc_2026_mfg"
BASE = "https://cann.aw4w.com/api"
UA = "Mozilla/5.0 (compatible; cann-lab-hist/1.0)"
RID = "b5e16059-73cf-494b-bfa6-17a87472d9ea"
OUTDIR = os.path.join(ROOT, "build", "analysis", "hist")
os.makedirs(OUTDIR, exist_ok=True)
LOG = os.path.join(ROOT, "build", "analysis", "a6_fetch.txt")
buf = []
def P(*a):
    s = " ".join(str(x) for x in a)
    buf.append(s); print(s)

def get(url, timeout=60, retries=3):
    last = None
    for i in range(retries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"{url}: {last}")

MAXPAGES = 60
cursor = None
seen_cursors = set()
pages = 0
all_snaps = {}
while pages < MAXPAGES:
    url = f"{BASE}/monitors/{RID}/history" + (f"?cursor={cursor}" if cursor else "")
    body = get(url)
    pages += 1
    fn = os.path.join(OUTDIR, f"radius_p{pages:03d}.json")
    open(fn, "wb").write(body)
    h = json.loads(body.decode("utf-8", "replace"))
    snaps = h.get("snapshots") or []
    new = 0
    for s in snaps:
        if s["capturedAt"] not in all_snaps:
            all_snaps[s["capturedAt"]] = s
            new += 1
    P(f"page {pages}: {len(body)}B snaps={len(snaps)} new={new} "
      f"totalUnique={len(all_snaps)} runs={len(h.get('runs') or [])} "
      f"histBest={'yes' if h.get('historicalBest') else 'no'} next={h.get('nextCursor')}")
    if pages == 1:
        P("  page1 keys:", sorted(h.keys()))
        P("  runs[0]:" if h.get("runs") else "  (no runs)",
          json.dumps((h.get("runs") or [{}])[0], ensure_ascii=False)[:800])
        hb = h.get("historicalBest")
        P("  historicalBest type:", type(hb).__name__,
          (json.dumps(hb, ensure_ascii=False)[:800] if hb is not None else ""))
    nc = h.get("nextCursor")
    if not nc or nc in seen_cursors:
        P("stop: no new cursor")
        break
    seen_cursors.add(nc)
    cursor = nc
    time.sleep(0.4)

series = sorted(all_snaps.values(), key=lambda s: s["capturedAt"])
P(f"\ncaptured unique snapshots: {len(series)}")
P(f"time span: {time.strftime('%m-%d %H:%M', time.localtime(series[0]['capturedAt']/1000))}"
  f" .. {time.strftime('%m-%d %H:%M', time.localtime(series[-1]['capturedAt']/1000))}")
json.dump(series, open(os.path.join(OUTDIR, "radius_series.json"), "w", encoding="utf-8", newline="\n"),
          ensure_ascii=False)
P("wrote radius_series.json")

open(LOG, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
