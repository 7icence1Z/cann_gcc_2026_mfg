# -*- coding: utf-8 -*-
"""对账：台账里每一炮的 kernel/host 源文件 mtime 是否早于发射时刻（mtime > 发射 = 盘上源码不等于打出去的那份）。"""
import io, os, hashlib, datetime, glob

ROOT = "ops/radius"


def parse_ts(s):
    return datetime.datetime.strptime(s.strip(), "%Y-%m-%d %H:%M:%S")


rows = []
for line in io.open("build/shotlog.tsv", encoding="utf-8"):
    if line.startswith("#"):
        continue
    p = line.rstrip("\n").split("\t")
    if len(p) < 5:
        continue
    rows.append(p)

dirs = sorted(os.path.basename(d) for d in glob.glob(ROOT + "/v*"))
out = []
bad = 0
for r in rows:
    ts, variant = parse_ts(r[0]), r[1]
    cand = [d for d in dirs if d == variant]
    if not cand:
        cand = [d for d in dirs if d.startswith(variant)]
    if not cand:
        out.append("%-24s %s  没有目录" % (variant, r[0]))
        continue
    # 取最近修改的候选（重名时）
    best = None
    for d in cand:
        for sub in ("op_kernel/radius.cpp", "op_host/radius.cpp"):
            p = os.path.join(ROOT, d, sub)
            if os.path.exists(p):
                m = os.path.getmtime(p)
                if best is None or m < best[0]:
                    best = (m, d, sub)
    m, d, sub = best
    mt = datetime.datetime.fromtimestamp(m)
    flag = "OK  " if mt <= ts else "LATE"
    if mt > ts:
        bad += 1
    out.append("%s %-24s fired %s  newest-src %s (%s)  n_cand=%d"
               % (flag, variant, r[0], mt.strftime("%Y-%m-%d %H:%M:%S"), d, len(cand)))

print("\n".join(out))
print("\nLATE 炮数 =", bad, "/", len(rows))
