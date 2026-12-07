# -*- coding: utf-8 -*-
"""Doc integrity + package inventory + diff-hunk overlap for v981 stacking."""
import hashlib, io, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / "ops" / "radius"

print("=" * 78)
print("[1] DOC INTEGRITY")
print("=" * 78)
for name in ("AGENTS.md", "FACTS.md"):
    p = ROOT / name
    b = p.read_bytes()
    crlf = b.count(b"\r\n")
    bad = sorted({c for c in b if c < 0x20 and c not in (0x0A, 0x09)})
    txt = b.decode("utf-8")
    print("%-12s %8d B  CRLF=%d  ctrl=%s  lines=%d"
          % (name, len(b), crlf, bad if bad else "none", txt.count("\n") + 1))
    for key in ("unsigned", "result[i].msg", "_read_compile_msg"):
        n = txt.count(key)
        print("    %-22s hit=%d" % (key, n))

print()
print("=" * 78)
print("[2] PACKAGE INVENTORY (v9xx, newest last)")
print("=" * 78)
rows = []
for d in sorted(R.iterdir()):
    if not d.is_dir():
        continue
    k = d / "op_kernel" / "radius.cpp"
    if not k.exists():
        continue
    b = k.read_bytes()
    rows.append((d.name, len(b), hashlib.md5(b).hexdigest().upper()))
rows.sort(key=lambda r: r[0])
for name, n, md5 in rows:
    if name.startswith("v9"):
        print("  %-28s %8d B  %s" % (name, n, md5))

print()
print("=" * 78)
print("[3] DIFF HUNKS vs v870-slim-mech")
print("=" * 78)


def lines_of(p):
    return io.open(p, "r", encoding="utf-8", newline="").read().split("\n")


BASE = R / "v870-slim-mech" / "op_kernel" / "radius.cpp"
base = lines_of(BASE)

import difflib

targets = [n for n, _, _ in rows if n in (
    "v981-tabfloatfix", "v980-tabc2vec", "v971-tabfloat", "v972-nbk8",
    "v975-vslat", "v970-tplkt", "v930-bulk", "v900-nbw",
    "v887-chain2x", "v941-probe-rows2x", "v961-bd8",
)]
for t in targets:
    p = R / t / "op_kernel" / "radius.cpp"
    if not p.exists():
        print("  %-24s MISSING" % t)
        continue
    cur = lines_of(p)
    sm = difflib.SequenceMatcher(None, base, cur, autojunk=False)
    hunks = [op for op in sm.get_opcodes() if op[0] != "equal"]
    add = sum(op[4] - op[3] for op in hunks)
    rm = sum(op[2] - op[1] for op in hunks)
    delta = len(cur) - len(base)
    print("  %-24s hunks=%-3d +%-4d -%-4d  dline=%+d" % (t, len(hunks), add, rm, delta))
    for tag, i1, i2, j1, j2 in hunks:
        span = "base[%d:%d] -> cur[%d:%d]" % (i1 + 1, i2, j1 + 1, j2)
        print("        %-8s %s  (%d/%d lines)" % (tag, span, i2 - i1, j2 - j1))
