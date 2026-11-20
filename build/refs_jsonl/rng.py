# -*- coding: utf-8 -*-
"""Print a content line range of one record (1-based, inclusive)."""
import json
import os
import sys

BASE = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"


def main():
    fn, ln = sys.argv[1], int(sys.argv[2])
    lo = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    hi = int(sys.argv[4]) if len(sys.argv) > 4 else 10 ** 9
    with open(os.path.join(BASE, fn), "rb") as f:
        for i, raw in enumerate(f, 1):
            if i == ln:
                o = json.loads(raw.decode("utf-8", errors="replace"))
                break
        else:
            print("not found")
            return
    print(f"### {fn}:{ln}  {o.get('path','')}")
    lines = (o.get("content") or o.get("summary", "")).splitlines()
    print(f"[{len(lines)} lines total]")
    for j in range(max(1, lo), min(len(lines), hi) + 1):
        print(f"{j:5d}| {lines[j-1]}")


if __name__ == "__main__":
    main()
