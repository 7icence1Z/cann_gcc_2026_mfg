import numpy as np, csv, io, statistics as st
for ds in ("c4","c5"):
    for tag in ("r0002","r0020"):
        p = r"build\v414_faith\results\timing_%s_%s.csv" % (ds, tag)
        a = {"A": [], "B": []}
        with io.open(p, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                a[row["arm"]].append(float(row["us"]))
        out = []
        for arm in ("A","B"):
            v = np.array(a[arm])
            blocks = v.reshape(-1, 30)
            med = np.median(blocks, axis=1)
            out.append("%s n=%d med=%.2f min=%.2f p10=%.2f p90=%.2f blockmed_sd=%.2f (%.2f%%)"
                       % (arm, len(v), np.median(v), v.min(), np.percentile(v,10), np.percentile(v,90),
                          med.std(ddof=1), 100*med.std(ddof=1)/np.median(v)))
        print(ds, tag, "|", " | ".join(out))
