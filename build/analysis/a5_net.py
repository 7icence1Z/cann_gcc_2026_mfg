# -*- coding: utf-8 -*-
"""A5: 探测 cann.aw4w.com 是否可达；只读、只写 build/analysis。"""
import json, os, urllib.request, urllib.error

ROOT = r"D:\cann_gcc_2026_mfg"
OUT = os.path.join(ROOT, "build", "analysis", "a5_net.txt")
BASE = "https://cann.aw4w.com/api"
UA = "Mozilla/5.0 (compatible; cann-lab-hist/1.0)"
buf = []
def P(*a): buf.append(" ".join(str(x) for x in a))

def get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()

P("== 探测 ==")
for url in [f"{BASE}/monitors"]:
    try:
        st, body = get(url)
        P(f"GET {url} -> {st}, {len(body)}B")
        d = json.loads(body.decode("utf-8", "replace"))
        mons = d["monitors"]
        P("monitors n =", len(mons))
        gcc = [m for m in mons if m.get("contest") == "gcc_2026_mfg"]
        P("gcc_2026_mfg n =", len(gcc))
        for m in gcc:
            if m.get("problem") == "radius":
                P("RADIUS monitor:")
                P(json.dumps(m, ensure_ascii=False, indent=1))
                rid = m["id"]
        # 存一份
        open(os.path.join(ROOT, "build", "analysis", "net_monitors.json"), "w", encoding="utf-8", newline="\n").write(
            json.dumps(d, ensure_ascii=False))
    except Exception as e:
        P(f"GET {url} FAIL: {type(e).__name__}: {e}")
        rid = None

if 'rid' in dir() and rid:
    url = f"{BASE}/monitors/{rid}/history"
    try:
        st, body = get(url)
        P(f"\nGET {url} -> {st}, {len(body)}B")
        open(os.path.join(ROOT, "build", "analysis", "net_radius_hist_p1.json"), "wb").write(body)
        h = json.loads(body.decode("utf-8", "replace"))
        P("keys:", list(h.keys()))
        P("snapshots n:", len(h.get("snapshots") or []))
        P("nextCursor:", h.get("nextCursor"))
        if h.get("snapshots"):
            s = h["snapshots"][0]
            P("snapshot[0] keys:", sorted(s.keys()))
            P("snapshot[0] raw (3000):")
            P(json.dumps(s, ensure_ascii=False)[:3000])
    except Exception as e:
        P(f"GET {url} FAIL: {type(e).__name__}: {e}")

open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(buf) + "\n")
print("wrote", OUT)
