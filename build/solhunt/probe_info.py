# -*- coding: utf-8 -*-
"""Probe GitCode user-info for the 11 submitters that passed all 8 radius cases,
and dump snapshot metadata (capturedAt, tbest) for citation."""
import io
import json
import os
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "build", "solhunt", "raw")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0"

USERS = ["xdInternet", "sownelayt", "bewater", "lonesomex", "24123084",
         "awaw_a", "We1chan", "Paramecium_killer", "StrayRN"]
# 算容升豪 / Doubao-Seed-1.5-Pro are non-ASCII / might not exist as logins; probed too.
EXTRA = ["Doubao-Seed-1.5-Pro"]

out = []
for u in USERS + EXTRA:
    url = "https://api.gitcode.com/api/v5/users/%s" % urllib.parse.quote(u) if False else \
        "https://api.gitcode.com/api/v5/users/" + urllib.parse.quote(u)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            js = json.loads(r.read().decode("utf-8", "replace"))
        out.append("%-22s HTTP 200 login=%s id=%s created=%s langs=%s" % (
            u, js.get("login"), js.get("id"), js.get("created_at"), js.get("top_languages")))
    except urllib.error.HTTPError as e:
        out.append("%-22s HTTP %d %s" % (u, e.code, url))
    except Exception as e:  # noqa
        out.append("%-22s ERR %r" % (u, e))
    time.sleep(0.5)

h = json.load(io.open(os.path.join(RAW, "radius_history.json"), encoding="utf-8"))
s = h["snapshots"][0]
out.append("")
out.append("snapshot.capturedAt = %s   rows=%d   hash=%s" % (s["capturedAt"], len(s["rows"]), s.get("hash")))
for t in s["testcases"]:
    out.append("  %s tbest=%s type=%s hidden=%s" % (t["label"], t["tbest"], t.get("type"), t.get("hidden")))
txt = "\n".join(out) + "\n"
io.open(os.path.join(RAW, "users_info.txt"), "w", encoding="utf-8", newline="\n").write(txt)
print("wrote users_info.txt")
