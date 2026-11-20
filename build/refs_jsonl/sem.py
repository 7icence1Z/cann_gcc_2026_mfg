# -*- coding: utf-8 -*-
"""Print matching lines (±context) from several records for semantic terms."""
import io
import json
import os
import re
import sys

BASE = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"
OUT = r"D:\cann_gcc_2026_mfg\build\refs_jsonl"

# default semantic regex
DEF = (r"语义|截断|扫描|升序|顺序|边界|局部号|全局号|<=\s*r|<\s*r\b|r\s*\*?\s*r|"
       r"ignore|max_num|ptr|edge_index|nonzero|argsort|排序|确定性|随机|"
       r"输出|填充|-1|tie|相等|dist")


def main():
    fn = sys.argv[1]
    linenos = [int(x) for x in sys.argv[2].split(",")]
    pat = sys.argv[3] if len(sys.argv) > 3 else DEF
    win = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    rx = re.compile(pat)
    want = set(linenos)
    found = {}
    with open(os.path.join(BASE, fn), "rb") as f:
        for i, raw in enumerate(f, 1):
            if i in want:
                o = json.loads(raw.decode("utf-8", errors="replace"))
                found[i] = o
            if len(found) == len(want):
                break
    for ln in linenos:
        o = found.get(ln)
        if not o:
            continue
        content = o.get("content") or o.get("summary", "")
        print("=" * 100)
        print(f"{fn}:{ln}  {o.get('path','')}")
        lines = content.splitlines()
        printed = 0
        for j, s in enumerate(lines, 1):
            if rx.search(s):
                lo = max(1, j - win)
                hi = min(len(lines), j + win)
                for k in range(lo, hi + 1):
                    print(f"{k:5d}| {lines[k-1]}")
                if win:
                    print("   ....")
                printed += 1
        print(f"[{printed} matched lines / {len(lines)} total]")


if __name__ == "__main__":
    main()
