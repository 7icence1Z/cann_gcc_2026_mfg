# -*- coding: utf-8 -*-
"""等满 20 min 间距门，然后发一炮：`python -B build/_fire_next.py <包名> [--now]`。

`_fire_due.py` 只负责**报**距门还差多少（它不会拦 `submit`）——今晚 19:57 那次就是这么破了门
（我手写 `submit`、没按它的读数分支）。本脚本把「等」和「发」绑在一起，杜绝第二次。
真实时刻一律取 `build/shotlog.tsv` 最后一行的第 2 列；`--now` 只在用户明确下令「立刻发」时用。
"""
import io, os, sys, time, datetime, subprocess

GAP_MIN = 20.4
LOOP_TS = r"build\shotlog.tsv"


def last_fire():
    rows = [l for l in io.open(LOOP_TS, encoding="utf-8", newline="").read().split("\n") if l.strip()]
    ts = rows[-1].split("\t")[1].strip()
    return datetime.datetime.strptime(ts, "%Y-%m-%d %H:%M:%S"), rows[-1].split("\t")[2]


def main():
    if len(sys.argv) < 2:
        print("usage: _fire_next.py <包名> [--now]")
        return 2
    pkg = sys.argv[1]
    now = "--now" in sys.argv
    t, who = last_fire()
    if now:
        print("[fire_next] --now：用户下令越过间距门（上一发 %s %s）" % (t.strftime("%H:%M:%S"), who))
    else:
        due = t + datetime.timedelta(minutes=GAP_MIN)
        while datetime.datetime.now() < due:
            left = (due - datetime.datetime.now()).total_seconds()
            if left > 90:
                print("[fire_next] %s 距门还差 %.1f min，睡 60 s" % (datetime.datetime.now().strftime("%H:%M:%S"), left / 60.0))
            time.sleep(30.0)
        print("[fire_next] %s 门已满（上一发 %s %s）" % (datetime.datetime.now().strftime("%H:%M:%S"),
                                                       t.strftime("%H:%M:%S"), who))
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", r"tools\cannjudge.py", "submit",
                        "--problem", "radius", "--dir", os.path.join("ops", "radius", pkg)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "").strip() + (r.stderr or "").strip()
    print(out.splitlines()[-1] if out else "(无输出)")
    print("[fire_next] 发的是 %s；现在 %s" % (pkg, datetime.datetime.now().strftime("%H:%M:%S")))
    return 0 if "sid=" in out or "success" in out else 1


if __name__ == "__main__":
    sys.exit(main())
