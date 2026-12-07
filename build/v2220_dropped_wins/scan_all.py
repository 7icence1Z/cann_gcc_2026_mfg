# -*- coding: utf-8 -*-
"""v2220 audit -- batch scanner over ops/radius/v1950*..v2217* NOTES + build ledgers.

READ-ONLY over the repo: it only reads files and writes into build/v2220_dropped_wins/.
No git, no submission, no package creation.

Outputs
  _scan/packages.tsv    one row per package: version, name, has_notes, bytes, sid(s),
                        title, status-line, n_pass, claim flags
  _scan/cells.tsv       one row per (package, sid) with the 8 per-cell us values when
                        available from build/shots_cache.json / build/shotlog.tsv /
                        build/shots_pending.tsv / in-NOTES tables
  _scan/claims.txt      every line that mentions money/µs/status, with package prefix
Run:  python -X utf8 -B build\v2220_dropped_wins\scan_all.py
"""
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "build", "v2220_dropped_wins", "_scan")
os.makedirs(OUT, exist_ok=True)

SID = re.compile(r"\b6b[0-9a-f]{22}\b")
NUM = re.compile(r"[-+]?\d+(?:\.\d+)?")
PKG = re.compile(r"^v(\d{3,4})")

# words that mark a "money" claim or a status worth reading
KEYS = ("未发", "已发", "未提交", "从未提交", "搁置", "放弃", "遗落", "遗漏", "没进",
        "判负", "回滚", "revert", "rollback", "拖累", "单点", "+0.5", "0.5 门槛",
        "门禁 PASS", "RESULT: PASS", "本地 PASS", "正交", "可叠加", "打包")


def read_text(p):
    for enc in ("utf-8", "gbk", "latin-1"):
        try:
            with io.open(p, "r", encoding=enc, newline="") as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    return ""


def version(name):
    m = PKG.match(name)
    return int(m.group(1)) if m else -1


# ---------------------------------------------------------------- packages ---
pkgs = []
for d in sorted(os.listdir(os.path.join(ROOT, "ops", "radius"))):
    full = os.path.join(ROOT, "ops", "radius", d)
    if not os.path.isdir(full):
        continue
    v = version(d)
    if v < 1950 or v > 2217:
        continue
    notes = os.path.join(full, "NOTES.md")
    txt = read_text(notes) if os.path.exists(notes) else ""
    lines = txt.splitlines()
    title = ""
    for l in lines[:6]:
        if l.startswith("#"):
            title = l.lstrip("# ").strip()
            break
    status = ""
    for l in lines[:40]:
        if any(k in l for k in ("状态", "sid", "未发", "已发")):
            status = l.strip()[:300]
            break
    sids = sorted(set(SID.findall(txt)))
    pkgfiles = []
    tot = 0
    for sub in ("op_kernel/radius.cpp", "op_host/radius.cpp",
                "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        fp = os.path.join(full, sub.replace("/", os.sep))
        if os.path.exists(fp):
            n = os.path.getsize(fp)
            tot += n
            pkgfiles.append(n)
    flags = ",".join(k for k in KEYS if k in txt)
    pkgs.append(dict(version=v, name=d, notes=len(txt), title=title,
                     status=status, sids=sids, total=tot, flags=flags,
                     nwords=len(txt)))

# ------------------------------------------------------- platform readings ---
cache = {}
cpath = os.path.join(ROOT, "build", "shots_cache.json")
if os.path.exists(cpath):
    cache = json.load(io.open(cpath, encoding="utf-8"))

shotlog = {}
lpath = os.path.join(ROOT, "build", "shotlog.tsv")
if os.path.exists(lpath):
    for ln in io.open(lpath, encoding="utf-8").read().splitlines():
        if ln.startswith("#") or not ln.strip():
            continue
        p = ln.split("\t")
        # two layouts coexist; the modern one is
        # ts variant sid Pass 8/8 score c1..c8 note
        sids = [x for x in p if SID.fullmatch(x)]
        if not sids:
            continue
        sid = sids[0]
        nums = []
        for x in p:
            try:
                nums.append(float(x))
            except ValueError:
                nums.append(None)
        # find a run of >=6 floats ending before the last free-text column
        floaty = [(i, x) for i, x in enumerate(nums) if x is not None]
        shotlog[sid] = dict(row=p, floats=floaty)

pending = {}
ppath = os.path.join(ROOT, "build", "shots_pending.tsv")
if os.path.exists(ppath):
    for ln in io.open(ppath, encoding="utf-8").read().splitlines():
        p = ln.split("\t")
        if len(p) < 2:
            continue
        pending[p[1]] = p[0]

# in-NOTES per-cell tables: lines with 8 numbers that look like us (3-8 range for
# c1/c2/c7/c8 and 60-1300 for c3..c6)
CELLROW = re.compile(r"^\s*\|?\s*`?v\d{3,4}[-\w]*`?\s*\|")

cells = []          # (variant, sid, [8 floats], source)


def eight(nums):
    if len(nums) < 8:
        return None
    cand = nums[-8:] if len(nums) >= 8 else nums
    a, b, c, d, e, f, g, h = cand
    if not (2 < a < 40 and 2 < b < 40 and 30 < c < 200 and 60 < d < 3000
            and 30 < e < 3000 and 20 < f < 3000 and 2 < g < 40 and 2 < h < 40):
        return None
    return cand


for sid, rec in cache.items():
    ts = [c.get("time_us") for c in rec.get("cases", [])]
    if len(ts) == 8 and all(isinstance(x, (int, float)) for x in ts):
        cells.append((rec.get("variant", "?"), sid, [float(x) for x in ts], "shots_cache"))
for sid, rec in shotlog.items():
    fl = [x for _, x in rec["floats"]]
    v = eight(fl)
    if v:
        cells.append((rec["row"][1] if len(rec["row"]) > 1 else "?", sid, v, "shotlog"))

# collapse to best-known per sid
bysid = {}
for variant, sid, v, src in cells:
    bysid.setdefault(sid, dict(variant=variant, cells=v, src=src))

# ------------------------------------------------------------ write tables ---
with io.open(os.path.join(OUT, "packages.tsv"), "w", encoding="utf-8", newline="\n") as f:
    f.write("ver\tpkg\tnotes_bytes\ttitle\tsids\tfiles_bytes\tflags\n")
    for p in pkgs:
        f.write("%d\t%s\t%d\t%s\t%s\t%d\t%s\n" % (
            p["version"], p["name"], p["notes"], p["title"],
            ",".join(p["sids"]), p["total"], p["flags"]))

with io.open(os.path.join(OUT, "cells.tsv"), "w", encoding="utf-8", newline="\n") as f:
    f.write("variant\tsid\tc1\tc2\tc3\tc4\tc5\tc6\tc7\tc8\tsrc\tpending\n")
    for sid, rec in sorted(bysid.items(), key=lambda kv: kv[1]["variant"]):
        v = rec["cells"]
        f.write("%s\t%s\t%s\t%s\t%d\n" % (
            rec["variant"], sid, "\t".join("%.3f" % x for x in v), rec["src"],
            1 if sid in pending else 0))

# packages -> known sid readings
prov = {}
for p in pkgs:
    for sid in p["sids"]:
        if sid in bysid:
            prov[p["name"]] = (sid, bysid[sid]["cells"])

with io.open(os.path.join(OUT, "pkg_with_readings.tsv"), "w", encoding="utf-8",
             newline="\n") as f:
    f.write("pkg\tsid\tc1\tc2\tc3\tc4\tc5\tc6\tc7\tc8\n")
    for name, (sid, v) in sorted(prov.items()):
        f.write("%s\t%s\t%s\n" % (name, sid, "\t".join("%.3f" % x for x in v)))

# ---------------------------------------------------------------- claims -----
with io.open(os.path.join(OUT, "claims.txt"), "w", encoding="utf-8", newline="\n") as f:
    for p in pkgs:
        full = os.path.join(ROOT, "ops", "radius", p["name"], "NOTES.md")
        if not os.path.exists(full):
            continue
        for i, ln in enumerate(read_text(full).splitlines(), 1):
            s = ln.strip()
            if not s or len(s) > 400:
                continue
            if any(k in s for k in KEYS):
                f.write("%s:L%d: %s\n" % (p["name"], i, s))

# build-side design/report docs
docdirs = [d for d in os.listdir(os.path.join(ROOT, "build"))
           if os.path.isdir(os.path.join(ROOT, "build", d)) and re.match(r"^v2\d{3}", d)]
with io.open(os.path.join(OUT, "build_claims.txt"), "w", encoding="utf-8",
             newline="\n") as f:
    for d in sorted(docdirs):
        full = os.path.join(ROOT, "build", d)
        for fn in sorted(os.listdir(full)):
            if not fn.lower().endswith((".md", ".txt")) or fn.startswith("_"):
                continue
            for i, ln in enumerate(read_text(os.path.join(full, fn)).splitlines(), 1):
                s = ln.strip()
                if not s or len(s) > 400:
                    continue
                if any(k in s for k in KEYS):
                    f.write("%s/%s:L%d: %s\n" % (d, fn, i, s))

print("packages        : %d" % len(pkgs))
print("with readings   : %d" % len(prov))
print("cells rows      : %d (cache %d / shotlog %d)" % (len(bysid), len(cache), len(shotlog)))
print("pending sids    : %d" % len(pending))
print("OUT             : %s" % OUT)
