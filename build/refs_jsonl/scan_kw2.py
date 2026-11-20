# -*- coding: utf-8 -*-
"""Step 2b: second keyword sweep with implementation-specific patterns.

Streams every jsonl line by line. Reports only meta + matched pattern names,
never bodies.
"""
import io
import json
import os
import time

BASE = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"
OUT = r"D:\cann_gcc_2026_mfg\build\refs_jsonl"
FILES = ["docs_analysis.jsonl", "code_elec.jsonl", "code_cann.jsonl",
         "code_s5s6_2024.jsonl", "code_skill.jsonl", "index.jsonl"]

# implementation-oriented patterns (lowercase substring on text.lower())
PATS = [
    "radius_cpu", "radius_cuda", "test_radius", "radius_graph", "torch_cluster",
    "torch-cluster", "pytorch_cluster", "_radius", "def radius", "radius(",
    "argsort", "nonzero()", "recall", "topk", "top_k", "first_k", "firstk",
    "kth", "cdist", "dist2", "dist_2", "l2_dist", "squared_dist",
    "pointnet", "dgcnn", "voxel", "grouping", "sampling",
    "golden", "benchmark", "aclnn", "reference_impl", "cpu_ref",
    "neighbor_index", "neighbours", "nbr", "idx_ptr", "ptr",
]

def main():
    rows = []
    counts = {}
    t0 = time.time()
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
                low = text.lower()
                m = [pt for pt in PATS if pt in low]
                if m:
                    counts.setdefault(fn, 0)
                    counts[fn] += 1
                    rows.append((fn, n, o.get("id", ""), o.get("operator", ""),
                                 o.get("path", ""), o.get("bytes", ""), len(text), m))
        print(f"[done] {fn} {n} lines", flush=True)
    with io.open(os.path.join(OUT, "kw_hits2.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("file\tlineno\tid\toperator\tpath\tbytes\tcontent_len\tmatched\n")
        for r in rows:
            f.write("\t".join(str(x) for x in r[:7]) + "\t" + ",".join(r[7]) + "\n")
    # summary
    print("total hits:", len(rows))
    from collections import Counter
    c = Counter()
    for r in rows:
        for m in r[7]:
            c[m] += 1
    for k, v in c.most_common():
        print(f"  {k:20s} {v}")
    print(f"elapsed {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
