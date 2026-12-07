# -*- coding: utf-8 -*-
"""v585 vs v550：七格逐字节对拍 + 计时（只记录，不作归因）。"""
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
PY = sys.executable
UB2 = r"build\_v549ab\ub2.py"
FXS = ["c1n1024", "c7n1024", "c5like", "c4like", "c2n1024", "c2s16", "c8n1024"]


def run(pk, fx, priv, reps="40"):
    p = subprocess.run([PY, "-X", "utf8", "-B", UB2, "run", pk, fx, priv, reps],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    o = (p.stdout or "") + (p.stderr or "")

    def g(k):
        m = re.search(k + r"=([0-9.]+)", o)
        return m.group(1) if m else "?"
    md = re.search(r"kernel md5 = ([0-9a-f]{32})", o)
    out = re.search(r"([0-9a-f]{32})\s+\S*out_", o)
    return {"kernel": md.group(1) if md else "?", "median": g("median"),
            "min": g("min"), "max": g("max"), "out": out.group(1) if out else "?"}


rows = []
for fx in FXS:
    a = run("v550", fx, "v550")
    b = run("v585", fx, "v585")
    rows.append((fx, a, b))
    print("%-9s v550 k=%s med=%s min=%s | v585 k=%s med=%s min=%s | OUT_md5 %s / %s"
          % (fx, a["kernel"][:8], a["median"], a["min"], b["kernel"][:8], b["median"], b["min"],
             a["out"][:8], b["out"][:8]))
print()
for fx, a, b in rows:
    print("%-9s OUT 逐字节相同: %s" % (fx, "YES" if a["out"] == b["out"] != "?" else "NO"))
