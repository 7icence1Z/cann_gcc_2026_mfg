# -*- coding: utf-8 -*-
"""Build the merged UB / trigger tables for STACK.md out of lay_*.txt sweeps."""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
FILES = [("v940", "lay_base_b20.txt"), ("v1480", "lay_s1_b20.txt"), ("v1482", "lay_s2_b20.txt")]
SUF = [("v940", "lay_base.txt"), ("v1480", "lay_s1.txt"), ("v1482", "lay_s2.txt")]


def load(fn):
    d = {}
    for l in io.open(os.path.join(HERE, fn), encoding="utf-8").read().split("\n"):
        m = re.match(r"^(vec|cells)\s+(\S+)\s+", l)
        if not m:
            continue
        kv = dict(re.findall(r"(\w+)=([\w\.]+)", l))
        d[m.group(2)] = kv
    return d


def table(names):
    tbs = [(tag, load(fn)) for tag, fn in names]
    rows = []
    for nm in names[0] and tbs[0][1]:
        r = [nm]
        for tag, d in tbs:
            k = d.get(nm, {})
            r.append("%s/%s" % (k.get("ubEnd", "-"), k.get("wEnd", "-")))
        k2 = tbs[-1][1].get(nm, {})
        r.append("%s/%s" % (k2.get("ubBase", "-"), k2.get("Lmax", "-")))
        rows.append(r)
    return rows


def main():
    for label, files in (("bn=40", SUF), ("bn=20", FILES)):
        tbs = [(tag, load(fn)) for tag, fn in files]
        names = sorted(tbs[0][1])
        live = [n for n in names if tbs[0][1][n].get("ubEnd", "0") != "0"
                or tbs[-1][1][n].get("ubEnd", "0") != "0"]
        print("#### %s  (%d/37 进 RadiusGridScan)" % (label, len(live)))
        print("| 用例 | v940 ubEnd/wEnd | v1480 | v1482 | v1482 ubBase/Lmax/perQF |")
        print("|---|---|---|---|---|")
        for nm in live:
            cells = []
            for tag, d in tbs:
                k = d.get(nm, {})
                cells.append("%s / %s" % (k.get("ubEnd", "-"), k.get("wEnd", "-")))
            k2 = tbs[-1][1][nm]
            print("| `%s` | %s | %s | %s | %s / %s / %s |" % (
                nm, cells[0], cells[1], cells[2],
                k2.get("ubBase", "-"), k2.get("Lmax", "-"), k2.get("perQF", "-")))
        mx = {}
        for tag, d in tbs:
            ue = max((int(v.get("ubEnd", "0") or 0) for v in d.values()), default=0)
            we = max((int(v.get("wEnd", "0") or 0) for v in d.values()), default=0)
            mx[tag] = (ue, we)
        print()
        print("峰值： " + "；".join("%s ubEnd %d / wEnd %d" % (t, v[0], v[1]) for t, v in mx.items()))
        print()
        for key in ("rowOK", "rowAll", "hoistGate", "lchainSeg", "gmsk"):
            print("触发 %s： %s" % (key, "  ".join(
                "%s=%s" % (t, sum(int(v.get(key, "0") or 0) for v in d.values())) for t, d in tbs)))
        print()


main()
