# -*- coding: utf-8 -*-
"""只读：合并多个台账，按 sid 去重，输出 µs 四格 + 该包 RadiusSmallDirect md5"""
import os, re, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, "ops", "radius")
LEDGERS = [
    "build/shotlog.tsv",
    "build/revive-ledger/shotlog.snapshot.tsv",
    "build/v2220_dropped_wins/_scan/shots_scored.tsv",
    "build/revive-numu/_shotlog_dump.tsv",
    "build/cellmix/shots_full.tsv",
]
F = r"-?\d+(?:\.\d+)?"


def read(p):
    with open(p, "rb") as f:
        return f.read().decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")


_us4cache = {}


def us4(pkg):
    if pkg in _us4cache:
        return _us4cache[pkg]
    kp = os.path.join(OPS, pkg, "op_kernel", "radius.cpp")
    r = (None, None)
    if pkg and os.path.exists(kp):
        t = read(kp)
        i = t.find("bool RadiusSmallDirect(")
        if i >= 0:
            i = t.rfind("\n", 0, i) + 1
            j = t.find("{", i)
            d = 0
            k = j
            while k < len(t):
                if t[k] == "{":
                    d += 1
                elif t[k] == "}":
                    d -= 1
                    if d == 0:
                        break
                k += 1
            b = t[i:k + 1]
            r = (hashlib.md5(b.encode("utf-8")).hexdigest()[:10], b.count("\n") + 1)
    _us4cache[pkg] = r
    return r


recs = {}
for lg in LEDGERS:
    p = os.path.join(ROOT, lg)
    if not os.path.exists(p):
        continue
    for line in read(p).split("\n"):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        cols = [c.strip() for c in line.split("\t")]
        sid = None
        var = None
        for c in cols:
            if re.fullmatch(r"6b[0-9a-f]{18,}", c):
                sid = c
                break
        for c in cols:
            if re.match(r"^v\d{3,4}[a-z]?-", c):
                var = c
                break
        if not var:
            continue
        # 找最长连续数字列，取最后 8 个
        runs = []
        cur = []
        for i, c in enumerate(cols):
            if re.fullmatch(F, c):
                cur.append((i, float(c)))
            else:
                if len(cur) >= 8:
                    runs.append(cur)
                cur = []
        if len(cur) >= 8:
            runs.append(cur)
        cells = None
        for run in runs:
            cells = [v for _, v in run[-8:]]
            break
        if cells is None:
            # 打包列 "a / b / c ..."
            for c in cols:
                parts = [x.strip() for x in c.split("/")]
                if len(parts) == 8 and all(re.fullmatch(F, x) for x in parts):
                    cells = [float(x) for x in parts]
                    break
        if cells is None:
            continue
        h, n = us4(var)
        if h is None:
            cand = [d for d in os.listdir(OPS) if d.startswith(var)]
            if cand:
                cand.sort(key=len, reverse=True)
                h, n = us4(cand[0])
        key = sid or (var, tuple(cells))
        old = recs.get(key)
        rec = (var, sid, cells, h, n, lg)
        if old is None or (old[3] is None and h is not None):
            recs[key] = rec

rows = sorted(recs.values(), key=lambda r: (r[0], r[1] or ""))
print("%-30s %-9s %7s %7s %7s %7s  %-10s %-5s %s" %
      ("variant", "sid8", "c1", "c2", "c7", "c8", "us4md5", "行数", "来源"))
print("-" * 118)
for var, sid, cells, h, n, lg in rows:
    if cells[1] > 30 or cells[7] > 30:
        continue
    print("%-30s %-9s %7.3f %7.3f %7.3f %7.3f  %-10s %-5s %s" %
          (var[:30], (sid or "?")[-8:], cells[0], cells[1], cells[6], cells[7], h or "-", n or "-", lg.split("/")[1]))
