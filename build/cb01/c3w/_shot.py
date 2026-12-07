# -*- coding: utf-8 -*-
"""Parse build/shotlog.tsv (UTF-8) and report c3 (case 3) history.

New-format rows put all eight per-case microseconds in field[3]
("a / b / c / d / e / f / g / h").  Old rows carry per-case text ("Pass prec=1 52.798us").
Only stdout is touched.
"""
import io
import re

PATH = r"build\shotlog.tsv"
NUM = re.compile(r"(?<![\w.])(\d+\.\d+)(?![\w.])")


def parse():
    rows = []
    with io.open(PATH, "r", encoding="utf-8", errors="replace") as f:
        for ln in f:
            ln = ln.rstrip("\n")
            if not ln or ln.startswith("#"):
                continue
            fs = ln.split("\t")
            if len(fs) < 4:
                continue
            nums = NUM.findall(fs[3])
            cs = [float(x) for x in nums] if len(nums) == 8 else None
            rows.append((fs[0], fs[1], fs[2], cs, fs[3]))
    return rows


def main():
    rows = parse()
    full = [r for r in rows if r[3] is not None]
    print("rows parsed: %d ; with full 8-cell list: %d" % (len(rows), len(full)))
    c3 = [(t, v, s, c[2]) for (t, v, s, c, _r) in full]
    print("\n== last 70 c3 readings ==")
    for t, v, s, x in c3[-70:]:
        print("%s  %-26s %8.3f" % (t, v, x))
    vals = sorted(x for *_, x in c3)
    n = len(vals)
    print("\n== c3 distribution over %d shots ==" % n)
    print("min %.3f  p05 %.3f  p25 %.3f  median %.3f  p75 %.3f  p95 %.3f  max %.3f"
          % (vals[0], vals[int(0.05 * n)], vals[int(0.25 * n)], vals[n // 2],
             vals[int(0.75 * n)], vals[int(0.95 * n)], vals[-1]))
    print("\n== c3 <= 68 ==")
    for t, v, s, x in sorted(c3, key=lambda r: r[3])[:20]:
        print("%s  %-26s %8.3f  sid=%s" % (t, v, x, s))
    print("\n== named packages ==")
    for key in ("v940", "v1231", "v1310", "v1460", "v1483", "v1502", "v1503",
                "v1520", "v1521", "v1593", "v1594", "v1600", "v983", "v982"):
        hit = [(t, v, s, c) for (t, v, s, c, _r) in full if key in v]
        print("--- %-6s : %d row(s)" % (key, len(hit)))
        for t, v, s, c in hit[-4:]:
            print("    %s  %-26s %s" % (t, v, " / ".join("%.2f" % x for x in c)))
    print("\n== rows (any format) whose volume mention v1231/v1310/v1460/v1593/v1594/v1600 ==")
    for (t, v, s, cs, raw) in rows:
        if any(k in v for k in ("v1231", "v1310", "v1460", "v1593", "v1594", "v1600")):
            print("    %s  %-26s sid=%s  raw=%s" % (t, v, s, raw[:90]))


if __name__ == "__main__":
    main()
