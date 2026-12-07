# -*- coding: utf-8 -*-
import io, os, re

L = io.open(r"build\shots_pending.tsv", encoding="utf-8", newline="").read().rstrip("\n").split("\n")
fired = {}
today = []
for ln in L:
    r = ln.split("\t")
    if len(r) < 4:
        continue
    fired[r[0]] = r[3]
    if r[3].startswith("2026-12-04"):
        today.append((r[3][11:19], r[0], r[1]))
print("12-04 已发 %d 发:" % len(today))
for t, n, s in today:
    print("   %s  %-24s %s" % (t, n, s))
print("\n最后一发: %s  %s" % (max(fired.values()), [k for k, v in fired.items() if v == max(fired.values())][0]))

# 已建但台账无记录（未发过）的包
dirs = sorted(d for d in os.listdir(r"ops\radius") if re.match(r"^v2[23]\d\d-", d))
unfired = [d for d in dirs if d not in fired]
print("\nops/radius 里 v22xx/v23xx 共 %d 个，台账查不到 %d 个：" % (len(dirs), len(unfired)))
for d in unfired:
    nt = os.path.join(r"ops\radius", d, "NOTES.md")
    head = ""
    if os.path.exists(nt):
        t = io.open(nt, encoding="utf-8", newline="").read().split("\n")
        for x in t:
            if x.strip() and not x.startswith("#"):
                head = x.strip()[:110]
                break
    print("   %-26s %s" % (d, head))
