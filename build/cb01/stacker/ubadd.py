# -*- coding: utf-8 -*-
"""Additivity check: is (v1480 - v940) exactly the sum of the four single-mechanism deltas?"""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
SINGLE = [("stack2", "lay_r1_b20.txt"), ("qyplane", "lay_r2_b20.txt"),
          ("gmask", "lay_r3_b20.txt"), ("lchain", "lay_r4_b20.txt")]


def load(fn):
    d = {}
    for l in io.open(os.path.join(HERE, fn), encoding="utf-8").read().split("\n"):
        m = re.match(r"^(vec|cells)\s+(\S+)\s+", l)
        if m:
            d[m.group(2)] = dict(re.findall(r"(\w+)=([\w\.]+)", l))
    return d


base, s1, s2 = load("lay_base_b20.txt"), load("lay_s1_b20.txt"), load("lay_s2_b20.txt")
sg = [(t, load(f)) for t, f in SINGLE]
names = [n for n in sorted(base) if int(s2[n].get("ubEnd", "0") or 0) > 0]
print("| 用例 | v940 | v1480 | v1482 | Σ单包Δ | 残差 | 结论 |")
print("|---|---|---|---|---|---|---|")
bad = 0
for nm in names:
    b = int(base[nm]["ubEnd"])
    a = int(s1[nm]["ubEnd"])
    c = int(s2[nm]["ubEnd"])
    tot = sum(int(d[nm]["ubEnd"]) - b for _, d in sg)
    res = (a - b) - tot
    if res:
        bad += 1
    print("| `%s` | %d | %d | %d | %+d | %+d | %s |" % (
        nm, b, a, c, tot, res, "缺 2 048 B 交互" if res == 2048 else ("可加" if res == 0 else "?")))
print()
print("残差非零 = %d / %d" % (bad, len(names)))
print()
print("逐格 Δ (v1480-v940, v1482-v1480):")
for nm in names:
    b, a, c = int(base[nm]["ubEnd"]), int(s1[nm]["ubEnd"]), int(s2[nm]["ubEnd"])
    print("  %-24s ubBase=%-7s Lmax=%s perQF=%-6s Δ1=%+6d Δ2=%+5d" % (
        nm, s2[nm].get("ubBase"), s2[nm].get("Lmax"), s2[nm].get("perQF"), a - b, c - a))
