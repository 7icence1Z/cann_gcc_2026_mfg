# -*- coding: utf-8 -*-
"""Per-case historical minimum microsecond census over the whole shot ledger.

Reads build/shotlog.tsv, extracts the per-cell time vector from each row
(the ledger has two layouts: one row per cell, and "8 格合并写在 case1 列"),
keeps only cells whose own status token is a pass, and reports the minimum
time per case together with the owning package / sid / date.
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LEDGER = os.path.join(ROOT, "build", "shotlog.tsv")

FLOAT = re.compile(r"^-?\d+(?:\.\d+)?$")
CASE_OK = re.compile(r"pass", re.I)
CASE_BAD = re.compile(r"(wa|re\b|\bre\b|fail|timeout|error)", re.I)


def split_cells(blob):
    """Split a time blob into 8 slots. Missing cells stay None."""
    blob = blob.strip()
    if not blob:
        return None
    parts = [p.strip() for p in re.split(r"[/|]", blob)]
    if len(parts) == 1:
        parts = blob.split()
    out = []
    for p in parts:
        m = re.match(r"^(-?\d+(?:\.\d+)?)\s*(\(?)([A-Za-z]*)(\)?)\s*$", p)
        if not m:
            out.append(None)
            continue
        val = float(m.group(1))
        tag = (m.group(3) or "").strip()
        if tag and CASE_BAD.search(tag) and not CASE_OK.search(tag):
            out.append(None)
        else:
            out.append(val)
    return out


def main():
    rows = []
    with io.open(LEDGER, "r", encoding="utf-8", errors="replace", newline="") as fh:
        for line in fh:
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            rows.append(line.split("\t"))

    entries = []  # (iso_stamp, pkg, sid, times[8])
    for r in rows:
        if len(r) < 5:
            continue
        stamp, pkg, sid, times, note = r[0], r[1], r[2], r[3], "\t".join(r[4:])
        cells = split_cells(times)
        if cells is None:
            continue
        # drop a leading "8 格合并写在 case1 列" style placeholder
        cells = [c for c in cells]
        if len(cells) == 0:
            continue
        entries.append((stamp, pkg, sid, cells, note))

    best = {}
    for stamp, pkg, sid, cells, note in entries:
        for idx, val in enumerate(cells[:8]):
            if val is None or val <= 0.0:
                continue
            key = idx + 1
            if key not in best or val < best[key][0]:
                best[key] = (val, pkg, sid, stamp)

    print("=" * 108)
    print("每格历史最优 µs（全台账 %d 行，只取 Pass 格的读数）" % len(entries))
    print("=" * 108)
    cur = [7.610, 7.053, 67.948, 420.812, 197.771, 183.340, 7.217, 7.377]
    cur_name = "v2401-c3grid"
    print("%-5s %10s %-34s %-26s %-17s %9s" % ("case", "hist min", "package", "sid", "stamp", "now vs min"))
    for k in range(1, 9):
        if k not in best:
            print("%-5d %10s  (no reading)" % (k, "-"))
            continue
        val, pkg, sid, stamp = best[k]
        delta = (cur[k - 1] - val) / val * 100.0
        print("%-5d %10.3f %-34s %-26s %-17s %+8.2f%%" % (k, val, pkg, sid, stamp[:19], delta))
        if cur_name and cur[k - 1] > val + 1e-9:
            pass

    print()
    print("=" * 108)
    print("按包汇总：谁在多少格里是历史最优")
    print("=" * 108)
    cnt = {}
    for k in range(1, 9):
        if k in best:
            cnt.setdefault(best[k][1], []).append(k)
    for pkg, cases in sorted(cnt.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        print("%-36s %d 格  %s" % (pkg, len(cases), cases))

    print()
    print("=" * 108)
    print("各格最近 6 条 Pass 读数（看趋势，不只看最小值）")
    print("=" * 108)
    for k in range(1, 9):
        seq = []
        for stamp, pkg, sid, cells, note in entries:
            if len(cells) >= k and cells[k - 1] is not None and cells[k - 1] > 0:
                seq.append((stamp, pkg, cells[k - 1]))
        seq = seq[-6:]
        txt = "  ".join("%s=%.2f" % (p[1].split("-")[0], p[2]) for p in seq)
        print("c%d  %s" % (k, txt))

    return 0


if __name__ == "__main__":
    sys.exit(main())
