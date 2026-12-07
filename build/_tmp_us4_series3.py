# -*- coding: utf-8 -*-
"""只读：shots_scored.tsv（到 12-02）的 µs 四格序列 + RadiusSmallDirect md5 + 同 md5 离散度"""
import os, re, hashlib, statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, "ops", "radius")
L = os.path.join(ROOT, "build", "v2220_dropped_wins", "_scan", "shots_scored.tsv")


def read(p):
    with open(p, "rb") as f:
        return f.read().decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")


_c = {}


def us4(pkg):
    if pkg in _c:
        return _c[pkg]
    r = "-"
    kp = os.path.join(OPS, pkg, "op_kernel", "radius.cpp")
    if os.path.isdir(os.path.join(OPS, pkg)) and os.path.exists(kp):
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
            r = hashlib.md5(t[i:k + 1].encode()).hexdigest()[:10]
    _c[pkg] = r
    return r


rows = []
for line in read(L).split("\n")[2:]:
    cols = line.split("\t")
    if len(cols) < 6:
        continue
    t, pkg, sid, npass, mean = cols[0], cols[1], cols[2], cols[3], cols[4]
    us = cols[-1].strip().split()
    if len(us) != 8:
        continue
    try:
        v = [float(x) for x in us]
    except ValueError:
        continue
    if v[1] > 30 or v[7] > 30 or v[0] > 30:
        continue
    rows.append((t, pkg, sid, float(mean), v, us4(pkg)))

print("共 %d 行有效读数\n" % len(rows))
print("%-19s %-28s %-9s %6s %7s %7s %7s %7s  %s" %
      ("time", "pkg", "sid8", "mean", "c1", "c2", "c7", "c8", "us4md5"))
print("-" * 118)
for t, pkg, sid, mean, v, h in rows[-46:]:
    print("%-19s %-28s %-9s %6.2f %7.3f %7.3f %7.3f %7.3f  %s" %
          (t[:19], pkg[:28], sid[-8:], mean, v[0], v[1], v[6], v[7], h))

print("\n" + "=" * 100)
print("同 md5 各格离散度（≥2 读数）")
print("=" * 100)
by = {}
for t, pkg, sid, mean, v, h in rows:
    by.setdefault(h, []).append(v)
for h, vs in sorted(by.items(), key=lambda kv: -len(kv[1])):
    if len(vs) < 2:
        continue
    out = []
    for idx, nm in ((0, "c1"), (1, "c2"), (6, "c7"), (7, "c8")):
        col = [x[idx] for x in vs]
        out.append("%s %.3f~%.3f (σ%.3f)" % (nm, min(col), max(col), statistics.pstdev(col)))
    print("%-11s n=%-3d %s" % (h, len(vs), "  ".join(out)))
