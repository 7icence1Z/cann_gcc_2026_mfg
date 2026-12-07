# -*- coding: utf-8 -*-
"""c2 形（m=20 K=32 D=2 bx=by=2 fp32）的 n 扫描：v550（向量三区） vs v585（标量三区）。

目的：找出「小 n 标量赢 / 大 n 向量赢」的交叉点，给门限一个**实测**数，而不是拍 128。
只做本地计时，不动台账、不发炮。
"""
import re
import subprocess
import sys
import pathlib

sys.stdout.reconfigure(encoding="utf-8")
PY = sys.executable
GEN = r"build\_v549ab\gen_long.py"
AB2 = r"build\_v549ab\ab2.py"
UB2 = r"build\_v549ab\ub2.py"
FXROOT = pathlib.Path(r"build\_v549ab\fx")
NS = [16, 32, 64, 128, 256, 512, 1024]


def call(args, timeout=1200):
    p = subprocess.run([PY, "-X", "utf8", "-B"] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return (p.stdout or "") + (p.stderr or "")


# 1) 生成并上传夹具（已存在就跳过上传）
made = []
for n in NS:
    name = "nsw%04d" % n
    d = FXROOT / name
    if not (d / "meta.txt").exists():
        out = call([GEN, str(d), "20", "32", str(n), "2", "2", "2", "fp32"])
        if "meta.txt" not in (p for p in out.split("\n")) and not (d / "meta.txt").exists():
            print("gen 失败 n=%d: %s" % (n, out[-300:]))
            continue
    made.append(name)
print("夹具:", made)

call([AB2, "ship"] + made)
call([AB2, "boot"])
for name in made:
    call([AB2, "pack", name])
print("pack 完成")


def run(pk, fx, priv, reps="40"):
    o = call([UB2, "run", pk, fx, priv, reps], timeout=900)
    def g(k):
        m = re.search(k + r"=([0-9.]+)", o)
        return float(m.group(1)) if m else -1.0
    md = re.search(r"kernel md5 = ([0-9a-f]{32})", o)
    out = re.search(r"([0-9a-f]{32})\s+\S*out_", o)
    return {"med": g("median"), "min": g("min"), "k": (md.group(1)[:8] if md else "?"),
            "out": out.group(1) if out else "?"}


print("\n%-9s %10s %10s | %10s %10s | 同OUT" % ("n", "v550 med", "v550 min", "v585 med", "v585 min"))
for name in made:
    a = run("v550", name, "v550")
    b = run("v585", name, "v585")
    print("%-9s %10.2f %10.2f | %10.2f %10.2f | %s" %
          (name, a["med"], a["min"], b["med"], b["min"], "YES" if a["out"] == b["out"] != "?" else "NO"))
