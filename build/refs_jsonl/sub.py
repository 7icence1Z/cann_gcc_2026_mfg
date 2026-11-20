# -*- coding: utf-8 -*-
"""Direct substring search over contents (patterns may contain commas)."""
import json
import os
import sys

BASE = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"
FILES = ["docs_analysis.jsonl", "code_elec.jsonl", "code_cann.jsonl",
         "code_s5s6_2024.jsonl", "code_skill.jsonl", "index.jsonl"]


def main():
    pats = sys.argv[1:]
    print("pats:", pats)
    n_hit = 0
    for fn in FILES:
        with open(os.path.join(BASE, fn), "rb") as f:
            for i, raw in enumerate(f, 1):
                o = json.loads(raw.decode("utf-8", errors="replace"))
                text = o.get("content")
                if text is None:
                    text = o.get("summary", "") or ""
                m = [p for p in pats if p in text]
                if m:
                    n_hit += 1
                    print(f"{fn}:{i}\t{o.get('bytes','')}B\t{m}\t{o.get('path','')[:130]}")
    print("hits:", n_hit)


if __name__ == "__main__":
    main()
