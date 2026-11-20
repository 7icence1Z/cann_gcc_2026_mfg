# -*- coding: utf-8 -*-
"""Final keyword coverage table: count records per pattern (case-insensitive)."""
import json
import os

BASE = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"
FILES = ["docs_analysis.jsonl", "code_elec.jsonl", "code_cann.jsonl",
         "code_s5s6_2024.jsonl", "code_skill.jsonl", "index.jsonl"]

PATS = [
    "radius", "neighbor", "neighbour", "knn", "pointcloud", "point_cloud",
    "point cloud", "ptr_x", "ptr_y", "ignore_same_index", "max_num_neighbors",
    "radiussample", "radius_sample", "furthestpoint", "furthest_point",
    "farthest", "ball", "ballquery", "ball_query", "fps", "grid_cluster",
    "chamfer", "poisson", "test_radius", "radius_cpu", "radius_graph",
    "torch_cluster", "golden.py", "first_k", "扫描序", "前 K", "(-1,-1)",
    "填充", "局部号", "全局号",
]
pats = [p.lower() for p in PATS]
tot = [0] * len(pats)
per = {fn: [0] * len(pats) for fn in FILES}

for fn in FILES:
    with open(os.path.join(BASE, fn), "rb") as f:
        for raw in f:
            o = json.loads(raw.decode("utf-8", errors="replace"))
            text = o.get("content")
            if text is None:
                text = o.get("summary", "") or ""
            low = text.lower()
            for k, p in enumerate(pats):
                if p in low:
                    per[fn][k] += 1
                    tot[k] += 1

hdr = "pattern\ttotal\tdocs\telec\tcann\ts5s6\tskill\tindex"
print(hdr)
for k, p in enumerate(PATS):
    print(f"{p}\t{tot[k]}\t" + "\t".join(str(per[fn][k]) for fn in FILES))
