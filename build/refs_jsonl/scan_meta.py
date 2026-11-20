# -*- coding: utf-8 -*-
"""Step 2: single streaming pass over each .jsonl.

Per file: count lines, collect per-record metadata, case-insensitive keyword
scan over 'content' (or 'summary' for index.jsonl).

Streaming only: one readline() at a time. 157 MB file never read() wholesale.
Writes:
  build/refs_jsonl/entries.tsv     all records (meta only, no code body)
  build/refs_jsonl/kw_hits.tsv     keyword hits (meta only, no code body)
  build/refs_jsonl/scan_summary.txt
"""
import json
import os
import sys
import time

BASE = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"
OUT = r"D:\cann_gcc_2026_mfg\build\refs_jsonl"

FILES = [
    "docs_analysis.jsonl",
    "code_elec.jsonl",
    "code_cann.jsonl",
    "code_s5s6_2024.jsonl",
    "code_skill.jsonl",
    "index.jsonl",
]

# lowercase pattern -> label. Each is a plain substring test on text.lower().
KEYWORDS = [
    ("radius", "radius"),
    ("neighbor", "neighbor"),
    ("neighbour", "neighbour"),
    ("knn", "knn"),
    ("pointcloud", "pointcloud"),
    ("point_cloud", "point_cloud"),
    ("point cloud", "point cloud"),
    ("ptr_x", "ptr_x"),
    ("ptr_y", "ptr_y"),
    ("ignore_same_index", "ignore_same_index"),
    ("max_num_neighbors", "max_num_neighbors"),
    ("radiussample", "RadiusSample"),
    ("furthestpoint", "FurthestPoint"),
    ("ballquery", "BallQuery"),
    ("ball", "ball"),
]

META_KEYS = ["id", "category", "season", "team", "operator", "path", "file",
             "lang", "lines", "bytes", "doc_no"]


def main():
    t_all = time.time()
    kw_counts = {name: {f: 0 for f in FILES} for _, name in KEYWORDS}
    id_index = {}          # id -> list of (file, lineno)
    per_file_counts = {}
    entries_f = open(os.path.join(OUT, "entries.tsv"), "w", encoding="utf-8", newline="\n")
    hits_f = open(os.path.join(OUT, "kw_hits.tsv"), "w", encoding="utf-8", newline="\n")
    entries_f.write("file\tlineno\t" + "\t".join(META_KEYS) + "\tcontent_len\n")
    hits_f.write("file\tlineno\tid\toperator\tpath\tbytes\tcontent_len\tmatched\n")

    for fn in FILES:
        p = os.path.join(BASE, fn)
        n = 0
        n_hit = 0
        t0 = time.time()
        with open(p, "rb") as fh:
            for raw in fh:
                n += 1
                try:
                    obj = json.loads(raw.decode("utf-8", errors="replace"))
                except Exception as e:
                    entries_f.write(f"{fn}\t{n}\tPARSE_FAIL\t{e}\t\t\t\t\t\t\t\t\t\n")
                    continue
                rid = obj.get("id", "")
                id_index.setdefault(rid, []).append((fn, n))
                text = obj.get("content")
                if text is None:
                    text = obj.get("summary", "") or ""
                clen = len(text)
                row = [str(obj.get(k, "")) for k in META_KEYS]
                entries_f.write(f"{fn}\t{n}\t" + "\t".join(row) + f"\t{clen}\n")

                low = text.lower()
                if len(low) > 0:
                    matched = []
                    for pat, label in KEYWORDS:
                        if pat in low:
                            matched.append(label)
                            kw_counts[label][fn] += 1
                    if matched:
                        n_hit += 1
                        hits_f.write(f"{fn}\t{n}\t{rid}\t{obj.get('operator','')}\t"
                                     f"{obj.get('path','')}\t{obj.get('bytes','')}\t{clen}\t"
                                     + ",".join(matched) + "\n")
        per_file_counts[fn] = (n, n_hit)
        print(f"[done] {fn}: {n} lines, {n_hit} keyword-hit records, "
              f"{time.time()-t0:.1f}s", flush=True)

    entries_f.close()
    hits_f.close()

    # ---- id overlap analysis ----
    lines = []
    lines.append("== line counts ==")
    for fn in FILES:
        lines.append(f"  {fn:24s} records={per_file_counts[fn][0]:7d}  kw_hit_records={per_file_counts[fn][1]:6d}")

    idx_ids = set()
    code_ids = {}
    doc_ids = set()
    for rid, where in id_index.items():
        for fn, ln in where:
            if fn == "index.jsonl":
                idx_ids.add(rid)
            elif fn == "docs_analysis.jsonl":
                doc_ids.add(rid)
            else:
                code_ids.setdefault(rid, []).append((fn, ln))

    lines.append("")
    lines.append("== id cardinality ==")
    lines.append(f"  unique ids total     = {len(id_index)}")
    lines.append(f"  unique ids in index  = {len(idx_ids)}")
    lines.append(f"  unique ids in code_* = {len(code_ids)}")
    lines.append(f"  unique ids in docs   = {len(doc_ids)}")
    lines.append(f"  code ids covered by index = {len(set(code_ids) & idx_ids)} / {len(code_ids)}")
    lines.append(f"  docs ids covered by index = {len(set(doc_ids) & idx_ids)} / {len(doc_ids)}")
    dup = {k: v for k, v in id_index.items() if len(v) > 1}
    lines.append(f"  ids appearing more than once (any file) = {len(dup)}")
    crossfile = {k: v for k, v in id_index.items() if len({f for f, _ in v}) > 1}
    lines.append(f"  ids appearing in more than one FILE     = {len(crossfile)}")
    if crossfile:
        for k, v in list(crossfile.items())[:10]:
            lines.append(f"    {k}: {v}")

    lines.append("")
    lines.append("== keyword hit counts (records, per file) ==")
    hdr = "  %-22s" % "keyword"
    for fn in FILES:
        hdr += "%12s" % fn.replace(".jsonl", "")
    lines.append(hdr)
    for _, label in KEYWORDS:
        row = "  %-22s" % label
        for fn in FILES:
            row += "%12d" % kw_counts[label][fn]
        lines.append(row)

    lines.append("")
    lines.append(f"total elapsed {time.time()-t_all:.1f}s")
    txt = "\n".join(lines)
    print(txt)
    with open(os.path.join(OUT, "scan_summary.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(txt + "\n")


if __name__ == "__main__":
    main()
