import csv, glob, sys

KEEP = ["Task ID", "Task Duration(us)", "Block Num", "aicore_time(us)",
        "aiv_time(us)", "aiv_total_cycles", "aiv_vec_time(us)", "aiv_vec_ratio",
        "aiv_scalar_time(us)", "aiv_scalar_ratio", "aiv_mte2_time(us)", "aiv_mte2_ratio",
        "aiv_mte3_time(us)", "aiv_mte3_ratio", "aiv_icache_miss_rate"]

for d in sys.argv[1:]:
    files = glob.glob(d + "/PROF_*/mindstudio_profiler_output/op_summary_*.csv")
    if not files:
        print("NO_OP_SUMMARY %s" % d)
        continue
    print("### %s" % d.rstrip("/").split("/")[-1])
    for f in files:
        rows = list(csv.DictReader(open(f)))
        print("  cols=%d rows=%d" % (len(rows[0]) if rows else 0, len(rows)))
        print("  " + " | ".join(["idx"] + [k.split("(")[0] for k in KEEP]))
        for i, r in enumerate(rows):
            vals = []
            for k in KEEP:
                v = (r.get(k) or "").strip()
                if k.endswith("(us)") or "ratio" in k:
                    try:
                        v = "%.3f" % float(v)
                    except Exception:
                        pass
                vals.append(v)
            print("  " + " | ".join([str(i)] + vals))
