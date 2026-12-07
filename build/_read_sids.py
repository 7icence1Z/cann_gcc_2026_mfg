# -*- coding: utf-8 -*-
"""按 sid 批量读数并逐格对账：`python -B build/_read_sids.py <sid>[:包名] ...`。

基准 = v648-finegate（现纪录 32.61）的判题机读数。每行输出：逐格 µs / Δ% / 均分 / 与基准的 Δ。
"""
import io, math, re, subprocess, sys

TB = [5.130, 4.563, 34.610, 94.263, 67.681, 38.860, 5.197, 4.660]
BASE = [8.670, 6.680, 67.969, 1301.435, 905.759, 413.536, 9.107, 7.690]
L = math.log(1.5)


def score(t, tb):
    return 100.0 if t <= tb else 100.0 / (1.0 + math.log(t / tb) / L)


def mean(t):
    return sum(score(a, b) for a, b in zip(t, TB)) / 8.0


def read(sid):
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", r"tools\cannjudge.py", "query", "--sid", sid],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    ts, st = [], []
    for ln in out.splitlines():
        m = re.match(r"\s+None\s+([0-9.]+)\s+-\s+(\w+)\s+(\S+)", ln)
        if m:
            ts.append(float(m.group(1)))
            st.append(m.group(2))
    head = re.search(r"status=(\w+)", out)
    return ts, st, (head.group(1) if head else "?")


def main():
    bm = mean(BASE)
    print("基准 v648 = %.2f  逐格 %s" % (bm, BASE))
    for arg in sys.argv[1:]:
        sid, _, tag = arg.partition(":")
        tag = tag or sid[:8]
        ts, st, status = read(sid)
        if len(ts) != 8:
            print("%-14s %s  读数不全：%s" % (tag, sid, ts))
            continue
        d = [(t / b - 1) * 100 for t, b in zip(ts, BASE)]
        m = mean(ts)
        print("%-14s %s  %s" % (tag, status, " ".join("%.3f" % t for t in ts)))
        print("%-14s Δ%%    %s   均分 %.2f (%+.2f)" % ("", " ".join("%+.1f" % x for x in d), m, m - bm))


if __name__ == "__main__":
    main()
