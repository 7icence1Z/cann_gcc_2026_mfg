# -*- coding: utf-8 -*-
"""[v2066] 从 v2066 包 kernel 里删掉整块「历史沿革」注释，把 4 文件总量压回 390 KiB 硬预算内。

只删**整行 `//` 注释**（语义零影响）；跳过文件头 40 行、跳过含 `[v2066]` 的行，
优先删「含版本号/血统/旧说法」的历史散文块，保护契约与公式说明。
"""
import io
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "ops" / "radius" / "v2066-c6-2dgrid"
KER = PKG / "op_kernel" / "radius.cpp"
TARGET = int(sys.argv[1]) if len(sys.argv) > 1 else 5300   # 至少腾出这么多字节
HIST = re.compile(r"v\d{4}")
HISTW = ("血统", "旧", "当时", "为什么", "此前", "上一版", "作废")

s = io.open(KER, "r", encoding="utf-8", newline="").read()
assert "\r" not in s
n0 = len(s.encode("utf-8"))
lines = s.split("\n")


def is_comment(l):
    return l.strip().startswith("//")


runs = []
i = 41
while i < len(lines):
    if is_comment(lines[i]):
        j = i
        while j < len(lines) and is_comment(lines[j]):
            j += 1
        runs.append((i, j))
        i = j
    else:
        i += 1

cand = []
for a, b in runs:
    blk = lines[a:b]
    nbytes = sum(len(x.encode("utf-8")) + 1 for x in blk)
    if nbytes < 300:
        continue
    if any("[v2066]" in x for x in blk):
        continue
    nh = sum(1 for x in blk if HIST.search(x) or any(w in x for w in HISTW))
    frac = float(nh) / float(len(blk))
    cand.append((0 if frac >= 0.35 else 1, -nbytes, a, b, nbytes, round(frac, 2)))

cand.sort()

drop = set()
freed = 0
for pref, negb, a, b, nbytes, frac in cand:
    if freed >= TARGET:
        break
    drop.update(range(a, b))
    freed += nbytes
    print("drop L%d-%d  %d B  hist=%.2f" % (a + 1, b, nbytes, frac))

print("total planned free = %d B  (target %d)" % (freed, TARGET))
if freed < TARGET:
    sys.exit("FAIL: not enough comment blocks (%d < %d)" % (freed, TARGET))

out = "\n".join(l for k, l in enumerate(lines) if k not in drop)
KER.write_text(out, encoding="utf-8", newline="\n")
b = KER.read_bytes()
print("kernel %d -> %d (-%d)  CR=%d LF=%d" % (n0, len(b), n0 - len(b), b.count(b"\r"), b.count(b"\n")))

tot = 0
for rel in ("op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_host/radius.cpp", "op_kernel/radius.cpp"):
    z = (PKG / rel).read_bytes()
    tot += len(z)
    print("  %-28s %7d B" % (rel, len(z)))
print("4-file total %d B  (limit 399360, headroom %d)" % (tot, 399360 - tot))
