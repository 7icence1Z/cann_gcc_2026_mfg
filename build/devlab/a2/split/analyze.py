# -*- coding: utf-8 -*-
"""汇总 split/split2/splitB 三次真机运行：逐轮中位、全局配对中位、A/B 差。"""
import pathlib
import re
import statistics as st

HERE = pathlib.Path(__file__).resolve().parent

PAT = {
    "host": re.compile(r"host=([0-9.]+) launch=([0-9.]+) sync=([0-9.]+) dev=([0-9.]+) total=([0-9.]+)"),
}


def parse(fn):
    rounds = []
    cur = None
    for line in (HERE / fn).read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("----- round"):
            cur = {"host": [], "launch": [], "sync": [], "dev": [], "total": [], "net": [],
                   "batch": None, "evfloor": None, "verify": None, "ws200": None, "idlesync": None,
                   "enqonly": None, "cold": None}
            rounds.append(cur)
        if cur is None:
            continue
        if line.startswith("SPLIT rep="):
            m = re.search(r"host=([0-9.]+) launch=([0-9.]+) sync=([0-9.]+) dev=([0-9.]+) total=([0-9.]+) net=([0-9.]+)", line)
            for k, v in zip(("host", "launch", "sync", "dev", "total", "net"), m.groups()):
                cur[k].append(float(v))
        elif line.startswith("DEV_BATCH"):
            cur["batch"] = float(line.split("per_us=")[1])
        elif line.startswith("CAL "):
            m = re.search(r"evfloor=([0-9.]+) idlesync=([0-9.]+) enqonly=([0-9.]+) ws200=([0-9.]+)", line)
            cur["evfloor"], cur["idlesync"], cur["enqonly"], cur["ws200"] = map(float, m.groups())
        elif line.startswith("RUN rc="):
            cur["verify"] = "PASS" if "verify=PASS" in line else line.strip()
        elif line.startswith("COLD "):
            m = re.search(r"host=([0-9.]+) launch=([0-9.]+) sync=([0-9.]+) dev=([0-9.]+) total=([0-9.]+)", line)
            cur["cold"] = list(map(float, m.groups()))
    return [r for r in rounds if r["host"]]


def med(v):
    return st.median(v) if v else float("nan")


def iqr(v):
    if not v:
        return (float("nan"), float("nan"))
    s = sorted(v)
    return s[len(s) // 4], s[(3 * len(s)) // 4]


def summarize(tag, fn):
    rs = parse(fn)
    print("=" * 72)
    print("%s  (%s): %d rounds, %d reps total" % (tag, fn, len(rs), sum(len(r["host"]) for r in rs)))
    keys = ("host", "launch", "sync", "dev", "total", "net")
    print("%-8s %9s %9s %9s %9s %9s %9s" % ("round", *keys))
    for i, r in enumerate(rs):
        print("%-8d %9.2f %9.2f %9.2f %9.2f %9.2f %9.2f" % (i, *[med(r[k]) for k in keys]))
    print("-" * 72)
    print("per-round-median 的跨轮中位 (10 轮):  " + "  ".join("%s=%.2f" % (k, med([med(r[k]) for r in rs])) for k in keys))
    print("全部 rep 的配对中位                :  " + "  ".join("%s=%.2f" % (k, med([v for r in rs for v in r[k]])) for k in keys))
    for k in ("host", "launch", "sync", "dev", "total"):
        lo, hi = iqr([v for r in rs for v in r[k]])
        print("   %-7s IQR %.2f .. %.2f" % (k, lo, hi))
    print("DEV_BATCH per_us      : " + ", ".join("%.2f" % r["batch"] for r in rs if r["batch"]))
    print("evfloor               : " + ", ".join("%.2f" % r["evfloor"] for r in rs if r["evfloor"] is not None))
    print("idlesync/enqonly/ws200: " + ", ".join("%.2f/%.2f/%.2f" % (r["idlesync"], r["enqonly"], r["ws200"]) for r in rs))
    print("verify                : " + ", ".join(str(r["verify"]) for r in rs))
    print("cold(host,launch,sync,dev,total) median: " +
          ", ".join("%.1f" % med([r["cold"][i] for r in rs]) for i in range(5)))
    return rs


def main():
    base = summarize("BASE  (v511 host 8C80F94C)", "splitB.log")
    twin = summarize("TWIN  (硬编码 tiling, 同一 kernel)", "split2.log")
    first = summarize("BASE-1 (第一轮 run, split.log)", "split.log")

    bh = med([v for r in base for v in r["host"]])
    th = med([v for r in twin for v in r["host"]])
    bdev = med([r["batch"] for r in base if r["batch"]])
    tdev = med([r["batch"] for r in twin if r["batch"]])
    bl = med([v for r in base for v in r["launch"]])
    bs = med([v for r in base for v in r["sync"]])
    bd = med([v for r in base for v in r["dev"]])
    bt = med([v for r in base for v in r["total"]])
    ev = med([r["evfloor"] for r in base if r["evfloor"] is not None])

    print("\n" + "#" * 72)
    print("派生量 (BASE, 全部 300 rep 配对)")
    print("  tiling 本体 A/B 差 (twin - base host) = %+.2f us  [<0 表示硬编码更快]" % (th - bh))
    print("  GetWS(host)=%.2f  enqueue(launch)=%.2f  sync=%.2f  event_dev=%.2f  total=%.2f" % (bh, bl, bs, bd, bt))
    print("  event floor=%.2f  =>  event_dev - floor = %.2f" % (ev, bd - ev))
    print("  设备纯执行 (30 内核批量/30) = %.2f us" % bdev)
    print("  sync - event_dev = %.2f (同步返回路径/唤醒)" % (bs - bd))
    print("  net = total - event_dev = %.2f" % (bt - bd))
    print("  host share(event口径) = (host+launch+sync)/total = %.1f%%" % (100.0 * (bh + bl + bs) / bt))
    print("  host share(判题口径, launch+sync only) = %.1f%%" % (100.0 * (bl + bs) / (bl + bs)))
    print("  device share of launch+sync = %.1f%%" % (100.0 * bdev / (bl + bs)))
    print("  device share of event window = %.1f%%" % (100.0 * bdev / bd))


if __name__ == "__main__":
    main()
