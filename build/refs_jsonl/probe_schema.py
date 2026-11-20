# -*- coding: utf-8 -*-
"""Step 1: read ONLY the first line of each .jsonl, print key names + value type/length/preview.

Preview rule: strings -> len + first 40 chars with newlines escaped.
Never print code bodies. Uses readline() so the 157 MB file is not slurped.
"""
import json
import os
import sys

BASE = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"

FILES = [
    "docs_analysis.jsonl",
    "code_elec.jsonl",
    "code_cann.jsonl",
    "code_s5s6_2024.jsonl",
    "code_skill.jsonl",
    "index.jsonl",
]


def preview(v):
    if isinstance(v, str):
        s = v.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
        head = s[:40]
        return f"str(len={len(v)}) :: {head!r}"
    if isinstance(v, (list, tuple)):
        return f"list(len={len(v)})"
    if isinstance(v, dict):
        return f"dict(keys={list(v.keys())[:12]})"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return f"int({v})"
    if isinstance(v, float):
        return f"float({v})"
    if v is None:
        return "null"
    return type(v).__name__


def main():
    out = []
    for name in FILES:
        p = os.path.join(BASE, name)
        size = os.path.getsize(p)
        out.append("=" * 78)
        out.append(f"FILE {name}  ({size:,} bytes)")
        with open(p, "rb") as fb:
            raw = fb.readline()
        # detect decoding
        try:
            line = raw.decode("utf-8")
            enc = "utf-8 ok"
        except UnicodeDecodeError as e:
            line = raw.decode("utf-8", errors="replace")
            enc = f"utf-8 FAILED ({e})"
        out.append(f"  first-line raw bytes = {len(raw):,}  ({enc})")
        try:
            obj = json.loads(line)
        except Exception as e:
            out.append(f"  JSON PARSE FAILED: {e}")
            out.append(f"  first 200 chars: {line[:200]!r}")
            continue
        out.append(f"  top-level type = {type(obj).__name__}")
        keys = list(obj.keys())
        out.append(f"  key count = {len(keys)}")
        for k in keys:
            out.append(f"    - {k!r:22s} : {preview(obj[k])}")
    txt = "\n".join(out)
    print(txt)
    dst = os.path.join(r"D:\cann_gcc_2026_mfg\build\refs_jsonl", "schema_probe.txt")
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(txt + "\n")


if __name__ == "__main__":
    main()
