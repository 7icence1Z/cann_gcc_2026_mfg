# -*- coding: utf-8 -*-
"""Extract one record's content (or keyword context) from a jsonl, by file:lineno.

Usage:
  python ctx.py code_cann.jsonl:3963                 -> meta + full content if <= maxfull
  python ctx.py code_cann.jsonl:4585 --kw ptr_x,ignore_same_index [--win 5]
Streams to the requested line only; never loads the whole file.
"""
import argparse
import io
import json
import os

BASE = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"
OUT = r"D:\cann_gcc_2026_mfg\build\refs_jsonl"


def fetch(fn, lineno):
    with open(os.path.join(BASE, fn), "rb") as f:
        for i, raw in enumerate(f, 1):
            if i == lineno:
                return json.loads(raw.decode("utf-8", errors="replace"))
    raise SystemExit(f"line {lineno} not found in {fn}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--kw", default="")
    ap.add_argument("--win", type=int, default=5)
    ap.add_argument("--maxfull", type=int, default=12000)
    ap.add_argument("--maxctx", type=int, default=40)
    a = ap.parse_args()

    fn, ln = a.target.rsplit(":", 1)
    ln = int(ln)
    o = fetch(fn, ln)
    content = o.get("content")
    if content is None:
        content = o.get("summary", "")
    meta = {k: o.get(k) for k in
            ("id", "category", "season", "team", "operator", "path", "file", "lang", "lines", "bytes", "doc_no")}
    buf = []
    buf.append(f"### {fn}:{ln}")
    for k, v in meta.items():
        buf.append(f"  {k} = {v!r}")
    buf.append(f"  content_len = {len(content)}")
    buf.append("-" * 90)
    lines = content.splitlines()
    if not a.kw and len(content) <= a.maxfull:
        for i, s in enumerate(lines, 1):
            buf.append(f"{i:5d}| {s}")
    else:
        kws = [k.lower() for k in a.kw.split(",") if k] if a.kw else []
        shown = set()
        for i, s in enumerate(lines, 1):
            low = s.lower()
            if any(k in low for k in kws):
                for j in range(max(1, i - a.win), min(len(lines), i + a.win) + 1):
                    if j in shown:
                        continue
                    shown.add(j)
                    if j == i:
                        buf.append(f"{j:5d}>| {lines[j-1]}")
                    else:
                        buf.append(f"{j:5d} | {lines[j-1]}")
                buf.append("   ....")
        if not shown:
            buf.append("(no keyword line found)")
    txt = "\n".join(buf)
    print(txt)
    safe = fn.replace(".jsonl", "") + "_" + str(ln) + ".txt"
    io.open(os.path.join(OUT, safe), "w", encoding="utf-8", newline="\n").write(txt + "\n")
    print(f"\n[saved] {safe}")


if __name__ == "__main__":
    main()
