# -*- coding: utf-8 -*-
"""Find every shot-ledger-like file in the repo and test which ones know v2202-c5-cidfold."""
import io
import os
import sys

ROOT = r"D:\cann_gcc_2026_mfg"
SKIP_DIRS = {".git", "refs", "node_modules", ".secret", "__pycache__", ".venv"}
NAME_HINTS = ("shot", "ledger", "fire", "submit", "record", "tape", "log")
EXT_OK = (".tsv", ".csv", ".json", ".jsonl", ".md", ".txt", ".log")

NEEDLE = "v2202"
NEEDLE2 = "6b0c"  # 12-02 sids start like this often; informational only


def size_of(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return -1


def main():
    cands = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            low = fn.lower()
            if not low.endswith(EXT_OK):
                continue
            full = os.path.join(dirpath, fn)
            sz = size_of(full)
            if sz <= 0 or sz > 40 * 1024 * 1024:
                continue
            hitname = any(h in low for h in NAME_HINTS)
            # also accept tabular data files regardless of name
            if low.endswith((".tsv", ".csv", ".jsonl")):
                hitname = True
            if not hitname:
                continue
            cands.append((full, sz))

    print("扫描到 %d 个候选文件" % len(cands))
    rows = []
    for full, sz in cands:
        try:
            with io.open(full, "r", encoding="utf-8", errors="replace", newline="") as fh:
                data = fh.read()
        except OSError:
            continue
        n_tab = data.count("\t")
        has = NEEDLE in data
        n_sid = data.count("6b0")
        if has or (n_tab > 500 and n_sid > 50):
            rows.append((full, sz, data.count("\n"), n_tab, has, n_sid))

    rows.sort(key=lambda r: (-r[1],))
    print()
    print("%-72s %10s %8s %9s %6s %7s" % ("file", "bytes", "lines", "tabs", "v2202", "6b0x"))
    for full, sz, nl, nt, has, ns in rows:
        print("%-72s %10d %8d %9d %6s %7d" % (full.replace(ROOT + "\\", ""), sz, nl, nt, has, ns))

    print()
    print("=" * 100)
    print("含 v2202 的文件里，v2202 相关行首 3 条：")
    for full, sz, nl, nt, has, ns in rows:
        if not has:
            continue
        with io.open(full, "r", encoding="utf-8", errors="replace", newline="") as fh:
            lines = fh.read().split("\n")
        got = 0
        for ln in lines:
            if NEEDLE in ln:
                print("  [%s] %s" % (os.path.basename(full), ln[:260]))
                got += 1
                if got >= 3:
                    break
    return 0


if __name__ == "__main__":
    sys.exit(main())
