# -*- coding: utf-8 -*-
import io, hashlib, os, subprocess

def stat(p):
    b = io.open(p, "rb").read()
    t = b.decode("utf-8")
    return (p, len(b), t.count("\n"), t.count("\r\n"),
            t.count(u"\ufffd"),
            sum(1 for c in t if ord(c) < 32 and c not in "\n\t"),
            hashlib.md5(b).hexdigest())

for p in [r"build\VERDICTS_1204.md", r"build\OVERNIGHT_1204_STATUS.md",
          r"build\stagetimer_REPORT.md", r"build\qtile_DESIGN.md",
          r"build\laneprobe.py", r"build\nhxprobe.py"]:
    print("%-38s %7d B  %4d 行  CRLF=%d  FFFD=%d  ctrl=%d  md5=%s" % stat(p))

print("\n--- 台账尾巴（shots_pending.tsv，date=第4列）---")
L = io.open(r"build\shots_pending.tsv", encoding="utf-8", newline="").read().rstrip("\n").split("\n")
print("rows=%d" % len(L))
for ln in L[-3:]:
    print("  " + ln)

print("\n--- 今日 ops/radius 新目录（12-04）---")
for d in sorted(os.listdir(r"ops\radius")):
    if d.startswith("v23"):
        print("  " + d)

print("\n--- git 状态（必须无暂存改动、无 commit）---")
r = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
lines = [x for x in r.stdout.split("\n") if x.strip()]
print("porcelain 非空行 %d 条，前 8 条：" % len(lines))
for x in lines[:8]:
    print("  " + x)
r2 = subprocess.run(["git", "log", "--oneline", "-1"], capture_output=True, text=True)
print("HEAD: " + r2.stdout.strip())
