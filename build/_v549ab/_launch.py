# -*- coding: utf-8 -*-
"""在真机上**后台**跑 rep.sh（前台跑 50 次会被网关 504 掐掉），然后轮询日志。

    python -X utf8 -B build/_v549ab/_launch.py start <fx> <priv> [N] [tag]
    python -X utf8 -B build/_v549ab/_launch.py poll <tag>
    python -X utf8 -B build/_v549ab/_launch.py tail <tag> [lines]
"""
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ab2", HERE / "ab2.py")
ab2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab2)
R = ab2.REM


def main(argv):
    op = argv[0]
    if op == "start":
        fx, pn = argv[1], argv[2]
        n = argv[3] if len(argv) > 3 else "50"
        tag = argv[4] if len(argv) > 4 else "%s_%s" % (fx, pn)
        out = "%s/rep_%s.out" % (R, tag)
        ab2.sh("pkill -f 'rep.sh %s ' >/dev/null 2>&1; sleep 1" % fx, 60)
        ab2.sh("cd %s && nohup bash %s/rep.sh %s %s %s %s > %s 2>&1 & echo LAUNCHED" % (R, R, fx, fx, pn, n, out), 120)
        ab2.sh("sleep 25; echo '--- 进度 ---'; wc -l < %s; tail -n 3 %s" % (out, out), 180)
    elif op == "poll":
        tag = argv[1]
        out = "%s/rep_%s.out" % (R, tag)
        ab2.sh("echo done_lines=$(grep -c '^[0-9]* rc=' %s 2>/dev/null); pgrep -f 'rep.sh' >/dev/null && echo STILL_RUNNING || echo FINISHED; "
               "grep -A99 'md5 分布' %s 2>/dev/null | head -20" % (out, out), 180)
    elif op == "tail":
        tag = argv[1]
        n = argv[2] if len(argv) > 2 else "12"
        ab2.sh("tail -n %s %s/rep_%s.out" % (n, R, tag), 180)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
