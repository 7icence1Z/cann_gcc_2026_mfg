# -*- coding: utf-8 -*-
import io, re
s = io.open("AGENTS.md", encoding="utf-8").read()
needles = ["298", "31.47", "14.30×", "13.22", "20 min", "NB = 2048", "v639 那一版", "+1.86", "298 / 298"]
for n in needles:
    idx = [m.start() for m in re.finditer(re.escape(n), s)]
    print("%-12s x%d" % (n, len(idx)))
    for i in idx[:3]:
        ln = s.count("\n", 0, i) + 1
        print("    L%d: %s" % (ln, s[max(0, i - 60):i + 70].replace("\n", " ⏎ ")))
