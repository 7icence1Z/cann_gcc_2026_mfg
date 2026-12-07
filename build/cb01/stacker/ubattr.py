# -*- coding: utf-8 -*-
"""Per-round UB attribution: v940 -> +stack2 -> +qyplane -> +gmask -> +lchain -> +idrow/hoist."""
import io, os, re, sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
COLS = [("v940", "lay_base_b20.txt"), ("+stack2", "lay_r1_b20.txt"),
        ("+qyplane", "lay_r2_b20.txt"), ("+gmask", "lay_r3_b20.txt"),
        ("+lchain", "lay_r4_b20.txt"), ("+idrow+hoist", "lay_s2_b20.txt")]


def load(fn):
    d = {}
    for l in io.open(os.path.join(HERE, fn), encoding="utf-8").read().split("\n"):
        m = re.match(r"^(vec|cells)\s+(\S+)\s+", l)
        if m:
            d[m.group(2)] = dict(re.findall(r"(\w+)=([\w\.]+)", l))
    return d


tb = [(t, load(f)) for t, f in COLS]
names = [n for n in sorted(tb[0][1]) if int(tb[-1][1][n].get("ubEnd", "0") or 0) > 0]

for key in ("ubEnd", "wEnd"):
    print("| 用例 | " + " | ".join(t for t, _ in tb) + " |")
    print("|---" * (len(tb) + 1) + "|")
    for nm in names:
        print("| `%s` | " % nm + " | ".join(
            (d.get(nm, {}).get(key) or "-") for _, d in tb) + " |")
    print()
    print("峰值：" + "  ".join("%s=%s" % (t, max(int(d.get(n, {}).get(key, "0") or 0) for n in names))
                             for t, d in tb))
    print()

# 逐机制的 UB 增量（对每个用例都算一遍，看是不是常数）
print("## 每机制 ΔubEnd（按 D/NB 归并，byte）")
groups = {}
for nm in names:
    vals = [int(d.get(nm, {}).get("ubEnd", "0") or 0) for _, d in tb]
    deltas = tuple(vals[i + 1] - vals[i] for i in range(len(vals) - 1))
    groups.setdefault(deltas, []).append(nm)
for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1])):
    print("Δ=%-28s  覆盖 %d 条： %s" % (str(k), len(v), ", ".join("`%s`" % x for x in v[:6]) +
                                       (" …" if len(v) > 6 else "")))
print()
print("## 每机制 ΔwEnd")
groups = {}
for nm in names:
    vals = [int(d.get(nm, {}).get("wEnd", "0") or 0) for _, d in tb]
    deltas = tuple(vals[i + 1] - vals[i] for i in range(len(vals) - 1))
    groups.setdefault(deltas, []).append(nm)
for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1])):
    print("Δ=%-28s  覆盖 %d 条： %s" % (str(k), len(v), ", ".join("`%s`" % x for x in v[:5]) +
                                       (" …" if len(v) > 5 else "")))
