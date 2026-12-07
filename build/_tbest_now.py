"""从一次提交取**当前官方 tbest**，并给任意一格 µs 序列重算衍生均分。

用法：
  python -X utf8 -B build/_tbest_now.py <sid>
  python -X utf8 -B build/_tbest_now.py <sid> 19.140 15.504 75.600 1559.979 1010.423 507.733 29.894 18.443

为什么要它：`tbest` 是跑步机（2026-11-21 09:2x 榜首刷新过一次），**所有历史均分立刻失效**；
台账不存 tbest，唯一可靠来源是任意一发提交返回的 `result[].best_time`。
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import cannjudge as cj  # noqa: E402

sid = sys.argv[1]
r = cj.request("GET", "/api/submissions/%s" % sid)
res = r["result"]
tbest = [c["best_time"] for c in res]
t = [c["time"] for c in res]


def mean_score(times):
    sc = [100.0 / (1.0 + math.log(a / b) / math.log(1.5)) for a, b in zip(times, tbest)]
    return sc, sum(sc) / len(sc)


sc, m = mean_score(t)
print("tbest    =", [round(x, 3) for x in tbest])
print("this t   =", [round(x, 3) for x in t])
print("this sc  =", [round(x, 2) for x in sc], "mean=%.2f" % m)
if len(sys.argv) >= 10:
    t2 = [float(x) for x in sys.argv[2:10]]
    sc2, m2 = mean_score(t2)
    print("given t  =", [round(x, 3) for x in t2])
    print("given sc =", [round(x, 2) for x in sc2], "mean=%.2f" % m2)
