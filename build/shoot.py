# -*- coding: utf-8 -*-
"""发炮守门器：记账 + 30min 间隔硬闸 + 额度推算。
用法:
  python build/shoot.py --check                 # 距上一炮多久、下一步最早何时
  python build/shoot.py --log v164-xxx SID --c1 Pass --c2 0.1872
历史炮只有 v163 有可信墙钟（此前的包由别的助手直发，未写 last_submit.txt）。
"""
import sys, os, io, datetime
LOG = "build/shotlog.tsv"
HEAD = "# time(+08:00)\tvariant\tsid\tcase1\tcase2\tnote\n"

def now():
    return datetime.datetime.now().astimezone()

def rows():
    if not os.path.exists(LOG):
        return []
    out = []
    for ln in io.open(LOG, encoding="utf-8").read().splitlines():
        if not ln or ln.startswith("#"):
            continue
        out.append(ln.split("\t"))
    return out

def last():
    r = rows()
    if not r:
        return None
    return datetime.datetime.fromisoformat(r[-1][0])

if "--check" in sys.argv:
    l = last()
    n = now()
    if l is None:
        print("无记录"); raise SystemExit(0)
    gap = (n - l).total_seconds() / 60.0
    print("上一炮: %s  变体 %s" % (l.strftime("%Y-%m-%dT%H:%M:%S%z"), rows()[-1][1]))
    print("现在  : %s" % n.strftime("%Y-%m-%dT%H:%M:%S%z"))
    print("间隔  : %.1f 分钟" % gap)
    ok = gap >= 30.0
    nxt = l + datetime.timedelta(minutes=30)
    print("30min 闸: %s（最早可发 %s）" % ("PASS" if ok else "BLOCK", nxt.strftime("%H:%M:%S")))
    used = 25
    print("额度  : 今日已用 %d，剩 %d（reset 24:00）" % (used, 50 - used))
    remain_min = (datetime.datetime.combine(n.date() + datetime.timedelta(days=1), datetime.time(0, 0), now().tzinfo) - n).total_seconds() / 60.0
    left = 50 - used
    print("窗口  : 剩 %.0f 分钟 / %d 炮 ⇒ 平均 %.1f 分钟一炮" % (remain_min, left, remain_min / max(left, 1)))
    raise SystemExit(0 if ok else 1)

if "--log" in sys.argv:
    i = sys.argv.index("--log")
    variant = sys.argv[i + 1]
    d = {"time": now().strftime("%Y-%m-%dT%H:%M:%S%z"), "variant": variant,
         "sid": "", "case1": "", "case2": "", "note": " ".join(sys.argv[i + 2:])}
    if not os.path.exists(LOG):
        io.open(LOG, "w", encoding="utf-8", newline="\n").write(HEAD)
    with io.open(LOG, "a", encoding="utf-8", newline="\n") as f:
        f.write("\t".join([d["time"], d["variant"], d["sid"], d["case1"], d["case2"], d["note"]]) + "\n")
    print("logged:", d["time"], variant)
    raise SystemExit(0)

print(__doc__)
