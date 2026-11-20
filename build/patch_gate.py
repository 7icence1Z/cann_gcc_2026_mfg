import io, sys
P = "tools/radius_ref.py"
s = io.open(P, encoding="utf-8").read()

def sub1(old, new, tag):
    global s
    n = s.count(old)
    if n != 1:
        print("FAIL %s: %d 次" % (tag, n)); sys.exit(1)
    s = s.replace(old, new); print("  ok", tag)

# 1) 新增 gate 维度：剔除是否只在 ignore_same 属性为真时才生效
sub1(
'''BYWINS = {''',
'''GATES = {
    "always": "无条件剔除（忽略 ignore_same 属性）",
    "attr":   "只在 ignore_same 属性为真时剔除（题面口径：仅同一点集才剔除）",
}
BYWINS = {''',
    "gates-dict")

sub1(
'''    for w in ("full", "suffix", "closed"):
        for e in ("none", "global", "local"):
            # full 窗不看批号 ⇒ by_win 对它无意义，不要生成两份重复格
            for bw in (("empty",) if w == "full" else ("empty", "clamp")):
                out.append({
                    "name": "%s|%s|%s" % (w, e, bw),
                    "window": w, "excl": e, "by_win": bw, "order": "scan",
                })''',
'''    for w in ("full", "suffix", "closed"):
        for e in ("none", "global", "local"):
            # full 窗不看批号 ⇒ by_win 对它无意义，不要生成两份重复格
            bylist = ("empty",) if w == "full" else ("empty", "clamp")
            # excl=none 时 gate 无意义，只留 always 一份
            glist = ("always",) if e == "none" else ("always", "attr")
            for bw in bylist:
                for g in glist:
                    out.append({
                        "name": "%s|%s|%s|%s" % (w, e, bw, g),
                        "window": w, "excl": e, "by_win": bw, "gate": g,
                        "order": "scan",
                    })''',
    "matrix-gate")

# 2) golden 里应用 gate
sub1(
'''    window, excl = cell["window"], cell["excl"]
    by_win = cell.get("by_win", "empty")
    order = cell.get("order", "scan")''',
'''    window, excl = cell["window"], cell["excl"]
    by_win = cell.get("by_win", "empty")
    gate = cell.get("gate", "always")
    order = cell.get("order", "scan")''',
    "golden-gate-var")

sub1(
'''        js = xb + np.nonzero(dist2(x[xb:xe], y[i], d) <= r2)[0]
        if excl == "global":
            js = js[js != i]
        elif excl == "local":
            yb = int(case.py[b])
            js = js[(js - xb) != (i - yb)]''',
'''        js = xb + np.nonzero(dist2(x[xb:xe], y[i], d) <= r2)[0]
        if excl != "none" and (gate == "always" or case.ignore_same):
            if excl == "global":
                js = js[js != i]
            else:
                yb = int(case.py[b])
                js = js[(js - xb) != (i - yb)]''',
    "golden-gate-apply")

# 3) 自检里旧的格名要带 gate
for old, new in [
    ('"suffix|none|empty"', '"suffix|none|empty|always"'),
    ('"full|none|empty"', '"full|none|empty|always"'),
    ('"closed|none|empty"', '"closed|none|empty|always"'),
    ('"suffix|global|empty"', '"suffix|global|empty|always"'),
    ('"suffix|none|empty"', '"suffix|none|empty|always"'),
    ('"suffix|global|clamp"', '"suffix|global|clamp|always"'),
]:
    if old in s:
        s = s.replace(old, new)
print("  ok 自检格名更新")

# 4) --cell 默认值
s = s.replace('ap.add_argument("--cell", default="suffix|none|empty")',
              'ap.add_argument("--cell", default="suffix|none|empty|always")')
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("radius_ref.py: gate 维度已加入")
