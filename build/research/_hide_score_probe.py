#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读探针：radi us 榜单逐格可见性 / tbest 历史 / 我们自己的行。"""
import json, math, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RANK = os.path.join(ROOT, "build", "research", "_tmp_contest", "rank_6af1ca066bd0f9be379a6c84.json")
HIST = os.path.join(ROOT, "build", "research", "_tmp_hist", "official_tbest.json")
OLD = os.path.join(ROOT, "data", "hist", "tbest.json")
LN15 = math.log(1.5)


def sc(t, tb):
    if not t or not tb:
        return None
    if t <= tb:
        return 100.0
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


r = json.load(open(RANK, encoding="utf-8"))
tcs = r["testcases"]
cfg = [t.get("tbest") for t in tcs]
print("=== rank_radius: total=%s  rows=%d  tcs=%d ===" % (r["total"], len(r["rows"]), len(tcs)))
print("tbest:", [round(v, 4) for v in cfg])
print("tc keys:", list(tcs[0].keys()))
print()
hdr = "%-4s %-9s %-7s %-24s %-17s %s"
for x in sorted(r["rows"], key=lambda z: -(z.get("score") or 0)):
    ts = [(e.get("time")) for e in (x.get("result") or [])]
    team = (x.get("team") or {}).get("team_name")
    nick = (x.get("user") or {}).get("nickname")
    print("%-4s %-9s %-7s %-18s %-14s %s" % (
        x.get("rank"), x.get("status"), x.get("score"), str(team)[:18], str(nick)[:14], x.get("create_time", "")[:19]))
    print("      times:", [round(v, 3) if isinstance(v, (int, float)) else v for v in ts])

print()
print("=== ours: look for [22.340,15.937,92.935,1572.428,1024.237,592.768,22.053,14.697] ===")
OURS = [22.340, 15.937, 92.935, 1572.428, 1024.237, 592.768, 22.053, 14.697]
for x in r["rows"]:
    ts = [(e.get("time")) for e in (x.get("result") or [])]
    if len(ts) != 8:
        continue
    d = 0.0
    for a, b in zip(ts, OURS):
        if isinstance(a, (int, float)) and b:
            d += abs(a - b) / b
    if d < 0.30:
        print("CANDIDATE dist=%.3f team=%s nick=%s rank=%s score=%s" % (
            d, (x.get("team") or {}).get("team_name"), (x.get("user") or {}).get("nickname"),
            x.get("rank"), x.get("score")))
        print("   times:", ts)

# 我们的行（按 team 里含关键字找）—— 打印全部 team 名，人工认领
print()
print("=== all team names ===")
for x in r["rows"]:
    print("  %-3s %-22s %-16s %s" % (x.get("rank"), str((x.get("team") or {}).get("team_name"))[:22],
                                      str((x.get("user") or {}).get("nickname"))[:16], x.get("status")))

# 对比 hist（新）与旧 tbest.json
if os.path.exists(HIST):
    d = json.load(open(HIST, encoding="utf-8"))
    for p in d["problems"]:
        if p.get("problem") == "radius":
            print()
            print("=== fresh hist radius ===")
            print("capturedAt", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(p["capturedAt"] / 1000)))
            print("tbest", [round(v, 4) for v in p["tbest"]])
            print("frontier", [round(v, 4) for v in p["frontier"]["times"]])
            print("holders", p["frontier"]["holders"])
            print("leader", p["leader"]["name"], p["leader"]["score"], [round(v, 3) for v in p["leader"]["times"]])
            print("snapshots", p["snapshots"], "covered_h", p["covered_h"], "activity24h", p["activity24h"],
                  "drops_all", p["drops_all"])
