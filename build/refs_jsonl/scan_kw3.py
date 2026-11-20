# -*- coding: utf-8 -*-
"""Step 2c: Chinese-term sweep (the cannjudge statement is Chinese, docs likely Chinese)."""
import io
import json
import os
from collections import Counter

BASE = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"
OUT = r"D:\cann_gcc_2026_mfg\build\refs_jsonl"
FILES = ["docs_analysis.jsonl", "code_elec.jsonl", "code_cann.jsonl",
         "code_s5s6_2024.jsonl", "code_skill.jsonl", "index.jsonl"]

PATS = [
    "扫描序", "前K", "前 K", "批内", "(-1, -1)", "(-1,-1)", "半径",
    "近邻", "点云", "邻域", "邻居索引", "同一batch", "同一 batch",
    "cannjudge", "判题", "golden", "基准实现", "参考实现", "对拍",
]


def main():
    rows = []
    for fn in FILES:
        p = os.path.join(BASE, fn)
        n = 0
        with open(p, "rb") as f:
            for raw in f:
                n += 1
                o = json.loads(raw.decode("utf-8", errors="replace"))
                text = o.get("content")
                if text is None:
                    text = o.get("summary", "") or ""
                m = [pt for pt in PATS if pt in text]
                if m:
                    rows.append((fn, n, o.get("id", ""), o.get("operator", ""),
                                 o.get("path", ""), o.get("bytes", ""), len(text), m))
        print(f"[done] {fn}", flush=True)
    with io.open(os.path.join(OUT, "kw_hits3.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("file\tlineno\tid\toperator\tpath\tbytes\tcontent_len\tmatched\n")
        for r in rows:
            f.write("\t".join(str(x) for x in r[:7]) + "\t" + ",".join(r[7]) + "\n")
    c = Counter()
    for r in rows:
        for m in r[7]:
            c[m] += 1
    print("total records:", len(rows))
    for k, v in c.most_common():
        print(f"  {k:12s} {v}")


if __name__ == "__main__":
    main()
