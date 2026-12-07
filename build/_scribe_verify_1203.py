# -*- coding: utf-8 -*-
"""Scribe 2026-12-03: independent verification of the four deliverables."""
import math, os, re, hashlib
from collections import Counter

TB = [5.130, 4.460, 31.128, 80.106, 60.555, 31.061, 5.197, 4.660]
ROWS = [
    ("13:15", "v2320-c3stream-sega", "6b10faff\u2026", [7.127, 6.604, 64.615, 420.415, 197.864, 187.467, 7.347, 7.170], "38.46"),
    ("14:02", "v2323-v2202-best", "6b110605\u2026", [7.350, 6.990, 65.289, 415.340, 199.711, 187.094, 7.077, 7.063], "38.19"),
    ("14:26", "v2324-csr-qbatch", "6b110b93\u2026", [7.134, 6.593, 66.853, 425.534, 201.454, 189.794, 7.230, 6.970], "38.63"),
    ("14:32", "v2328-us4-b10", "6b110ce7\u2026", [7.210, 7.031, 62.185, 417.485, 200.514, 178.420, 7.410, 7.293], "37.89"),
    ("17:15", "v2304-c6-batchcast", "6b113336\u2026", [7.180, 6.853, 65.360, 421.767, 200.580, 189.897, 7.290, 7.193], "38.07"),
    ("17:27", "v2316-t104-combo", "6b1135ff\u2026", [7.097, 6.894, 66.231, 418.085, 201.707, 189.440, 7.313, 7.244], "38.01"),
    ("17:57", "v2333-c3-k64", "6b113d1c\u2026", [7.414, 7.000, 64.721, 423.332, 198.934, 188.337, 7.457, 7.134], "37.56"),
    ("18:28", "v2242-us4-floor", "6b11443985ad43bbe04991a6", [9.424, 8.850, 67.581, 424.212, 204.201, 192.337, 9.380, 11.214], "30.82"),
    ("18:51", "v2334-us4-b16", "6b1149c785ad43bbe05da07a", [8.913, 7.587, 66.210, 425.100, 196.590, 188.757, 9.367, 9.383], "32.69"),
    ("19:32", "v2335-us4-fma", "6b11536185ad43bbe080b535", [7.170, 6.683, 64.311, 422.002, 196.424, 187.501, 7.177, 6.917], "38.83"),
]
CELLS = ["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8"]
FILES = ["build/DAY_20261203_TABLE.md", "build/CLOSED_LINES_20261203.md", "build/DOC_INDEX_1203.md"]

fail = []


def chk(cond, msg):
    print(("  OK  " if cond else "  FAIL ") + msg)
    if not cond:
        fail.append(msg)


def score(t, b):
    r = t / b
    if r <= 1.0:
        return 100.0
    return 100.0 / (1.0 + math.log(r) / 0.405465)


print("=== 1. raw self-checks (bytes) ===")
for p in FILES + ["build/shots_pending.tsv"]:
    b = open(p, "rb").read()
    t = b.decode("utf-8")
    ctrl = [ord(c) for c in t if ord(c) < 0x20 and c not in "\n\t"]
    print("  %-38s %6d B %4d lines CRLF=%d BOM=%s ctrl=%d FFFD=%d"
          % (p, len(b), t.count("\n"), b.count(b"\r\n"), b[:3] == b"\xef\xbb\xbf",
             len(ctrl), t.count("\ufffd")))
    chk(b.count(b"\r\n") == 0, p + " has no CRLF")
    chk(b[:3] != b"\xef\xbb\xbf", p + " has no BOM")
    chk(len(ctrl) == 0, p + " has no control chars")
    chk(t.count("\ufffd") == 0, p + " has no U+FFFD")

# the backup must preserve the original bytes verbatim (it is a backup, not a deliverable)
bak = open("build/shots_pending.bak.tsv", "rb").read()
print("  %-38s %6d B (backup: bytes intentionally unchanged, 1 CRLF kept)" % ("build/shots_pending.bak.tsv", len(bak)))

day = open("build/DAY_20261203_TABLE.md", encoding="utf-8").read()
closed = open("build/CLOSED_LINES_20261203.md", encoding="utf-8").read()
index = open("build/DOC_INDEX_1203.md", encoding="utf-8").read()
chk("\u26d4" in closed and "\u23d4" not in closed, "CLOSED has U+26D4 and no U+23D4")

print("=== 2. DAY table rows are verbatim ===")
body = day.split("## 1. \u5f53\u65e5\u603b\u8868")[1].split("## 2.")[0]
data = [l for l in body.split("\n") if l.startswith("| ") and not l.startswith("| \u65f6\u95f4")]
chk(len(data) == 10, "10 data rows in section 1 (got %d)" % len(data))
for row, (tm, pkg, sid, v, mean) in zip(data, ROWS):
    cells = [c.strip().replace("**", "") for c in row.strip().strip("|").split("|")]
    ok = (len(cells) == 12 and cells[0] == tm and cells[1] == pkg and cells[2] == sid
          and all(cells[3 + i] == "%.3f" % v[i] for i in range(8)) and cells[11] == mean)
    chk(ok, "row %s %s verbatim" % (tm, pkg))
    if not ok:
        print("    got:", cells)

print("=== 3. (a) per-cell min ===")
for i in range(8):
    best = min(v[i] for _, _, _, v, _ in ROWS)
    ok = ("| %s | **%.3f**" % (CELLS[i], best)) in day
    chk(ok, "%s min %.3f present" % (CELLS[i], best))

print("=== 4. (b) recomputed scores match printed ===")
blocks = re.split(r"### 4\.\d+ ", day.split("## 5.")[0])[1:]
total_mismatch = 0
for blk, (tm, pkg, sid, v, mean) in zip(blocks, ROWS):
    lines = [l for l in blk.split("\n") if re.match(r"^\| c\d ", l)]
    if len(lines) != 8:
        fail.append("block %s has %d cell rows" % (pkg, len(lines)))
        continue
    for i, l in enumerate(lines):
        cells = [c.strip() for c in l.strip().strip("|").split("|")]
        want = ["c%d" % (i + 1), "%.3f" % v[i], "%.3f" % TB[i], "%.6f" % (v[i] / TB[i]),
                "%.6f" % math.log(v[i] / TB[i]),
                "%.6f" % (math.log(v[i] / TB[i]) / 0.405465),
                "%.6f" % (1 + math.log(v[i] / TB[i]) / 0.405465),
                "**%.3f**" % score(v[i], TB[i])]
        if cells != want:
            total_mismatch += 1
            print("    MISMATCH", pkg, CELLS[i], cells, want)
chk(total_mismatch == 0, "80 cell rows match recomputation (mismatches=%d)" % total_mismatch)

print("=== 5. (c) arithmetic ceiling ===")
mins = [min(v[i] for _, _, _, v, _ in ROWS) for i in range(8)]
ups = [score(mins[i], TB[i]) for i in range(8)]
print("  per-cell min scores:", ["%.3f" % x for x in ups])
chk("**%.3f**" % (sum(ups) / 8.0) in day, "ceiling mean %.3f present" % (sum(ups) / 8.0))
chk("39.381" in day, "ceiling mean literal 39.381 present")

print("=== 6. tbest list and formula present ===")
for x in TB:
    chk(("%.3f" % x) in day, "tbest %.3f appears" % x)
chk("0.405465" in day, "ln1.5 literal present")

print("=== 7. TSV dedupe result ===")
tlines = open("build/shots_pending.tsv", "rb").read().decode("utf-8").split("\n")
tlines = [l for l in tlines if l]
chk(len(tlines) == 595, "595 records (got %d)" % len(tlines))
chk(all(l.count("\t") + 1 == 4 for l in tlines), "all records have 4 fields")
sids = [l.split("\t")[1] for l in tlines]
chk(max(Counter(sids).values()) == 1, "no duplicate sid remains")
chk(sum(1 for l in tlines if "v2335-us4-fma" in l) == 1, "v2335 appears exactly once")
bak = open("build/shots_pending.bak.tsv", "rb").read()
chk(len(bak) == 36678, "backup size 36678 (got %d)" % len(bak))
chk(hashlib.md5(bak).hexdigest() == "590fdca2d04407ec61d833626dcf3010", "backup md5 = original")

print("=== 8. DOC_INDEX entries exist ===")
rows = [l for l in index.split("\n") if l.startswith("| `build/")]
chk(len(rows) == 9, "9 index rows (got %d)" % len(rows))
for l in rows:
    p = l.split("`")[1]
    chk(os.path.exists(p), "exists: " + p)

print("=== RESULT: %s (%d failures) ===" % ("PASS" if not fail else "FAIL", len(fail)))
for m in fail:
    print("  -", m)
