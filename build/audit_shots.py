# -*- coding: utf-8 -*-
"""audit_shots —— 审计「每一炮的成绩和耗时」到底记没记、记在哪三处、缺什么。

三处台账：
  build/shotlog.tsv    机器可读的逐炮表（time / variant / sid / case1 / case2 / note / cases3to8（21:1x 新增））
  ops/radius/SHOTS.md  人读表
  ops/radius/LEDGER.md 长台账（每炮的动机与读数）
另外每个包自己的 NOTES.md 通常会写提交号与读数，这是最后一个信息源。

判定口径：
  "记了成绩" = 该炮的用例1/用例2 读数能在某个来源里找到（Pass + µs 或 precision）
  "记了耗时" = 用例1 的 µs 时间出现过
  "记了提交号" = 出现 24 位十六进制 sid
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SID_RE = re.compile(r"\b[0-9a-f]{24}\b")
US_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:us|µs|μs)")
PREC_RE = re.compile(r"0\.\d{3,}")


def read(p):
    try:
        return io.open(p, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def main():
    shotlog = read(os.path.join(ROOT, "build", "shotlog.tsv"))
    shots_md = read(os.path.join(ROOT, "ops", "radius", "SHOTS.md"))
    ledger = read(os.path.join(ROOT, "ops", "radius", "LEDGER.md"))

    base = os.path.join(ROOT, "ops", "radius")
    variants = sorted(d for d in os.listdir(base)
                      if d.startswith("v") and os.path.isdir(os.path.join(base, d)))
    rows = []
    for v in variants:
        notes = read(os.path.join(base, v, "NOTES.md")) + read(os.path.join(base, v, "PROBE.md"))
        sids = sorted(set(SID_RE.findall(notes)))
        us = US_RE.findall(notes)
        pr = [p for p in PREC_RE.findall(notes)]
        has = lambda t: (v in t)
        rows.append({
            "v": v,
            "sid": sids[0] if sids else "",
            "nsid": len(sids),
            "us": us[0] if us else "",
            "prec": pr[-1] if pr else "",
            "shotlog": v in shotlog or (sids[0] in shotlog if sids else False),
            "shots_md": has(shots_md),
            "ledger": has(ledger),
        })

    print("变体总数 %d" % len(rows))
    print()
    hdr = "%-24s %-26s %-8s %-7s %-6s %-6s %-6s" % (
        "variant", "sid", "case1us", "prec", "log", "SHOTS", "LEDGER")
    print(hdr)
    print("-" * len(hdr))
    miss_all = []
    for r in rows:
        nrec = int(r["shotlog"]) + int(r["shots_md"]) + int(r["ledger"])
        print("%-24s %-26s %-8s %-7s %-6s %-6s %-6s" % (
            r["v"], r["sid"] or "(无 sids=%d)" % r["nsid"], r["us"] or "-",
            r["prec"] or "-", "Y" if r["shotlog"] else ".", "Y" if r["shots_md"] else ".",
            "Y" if r["ledger"] else "."))
        if nrec == 0:
            miss_all.append(r["v"])

    print()
    print("三处台账全都没有的变体（%d）: %s" % (len(miss_all), ", ".join(miss_all) or "无"))
    nosid = [r["v"] for r in rows if not r["sid"]]
    print("NOTES.md 里没有提交号的变体（%d）: %s" % (len(nosid), ", ".join(nosid) or "无"))
    nous = [r["v"] for r in rows if not r["us"]]
    print("NOTES.md 里没有 µs 耗时的变体（%d）: %s" % (len(nous), ", ".join(nous) or "无"))
    print()
    print("shotlog 行数: %d" % len([l for l in shotlog.splitlines() if l and not l.startswith("#")]))
    print("SHOTS.md 里的炮行: %d" % len([l for l in shots_md.splitlines() if l.startswith("|")]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
