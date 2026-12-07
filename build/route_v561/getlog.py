# -*- coding: utf-8 -*-
"""取 v561-bare 的编译错误上下文（远端 build.log / gen.log 尾部）。"""
import sys

sys.path.insert(0, r"build\route_v552")
import lock

NAME = sys.argv[1] if len(sys.argv) > 1 else "v561-bare"
LINES = sys.argv[2] if len(sys.argv) > 2 else "60"

Q = r"""
set +e
V=/workspace/dsh/variants/%s
echo "== build.log tail =="
tail -%s $V/logs/build.log
echo "== error lines =="
grep -n -i -E 'error|错误' $V/logs/build.log | head -40
""" % (NAME, LINES)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with lock.held("v561-log"):
        lock.run_script_text(Q, "v561_log.sh", timeout=300)
