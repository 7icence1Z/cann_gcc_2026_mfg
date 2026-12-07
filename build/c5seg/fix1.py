# -*- coding: utf-8 -*-
# 剥掉旧 SELF-CHECK 块 + 两处行号措辞修正，然后用 selfcheck.py 重新生成块。
import io, os

p = os.path.join("build", "c5seg", "REPORT.md")
t = io.open(p, encoding="utf-8", newline="").read()
m = "\n---\n\n## SELF-CHECK"
if m in t:
    t = t[:t.index(m)] + "\n"
reps = [
    ("`L4304–4316` 的自适应", "`L4305–4316` 的自适应"),
    ("**成功即 `return`**\n（`L5794` 后紧跟 `if (...) { return; }`）", "**调用式本身就是 `if (…) { return; }`，成功即返回**"),
]
for a, b in reps:
    if a not in t:
        print("WARN not found:", a[:40])
    t = t.replace(a, b)
io.open(p, "w", encoding="utf-8", newline="").write(t)
print("rewritten, bytes", len(t.encode("utf-8")), "lines", t.count("\n"))
