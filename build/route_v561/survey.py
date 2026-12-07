# -*- coding: utf-8 -*-
"""v561 只读勘察：远端 bin/a2 路径、driver2w 位置、四个臂的 build/install 状态。"""
import sys

sys.path.insert(0, r"build\route_v552")
import lock

Q = r"""
set +e
D=/workspace/dsh/route_v561
echo "== date =="; date '+%F %T %Z'
echo "== bin =="; ls -l /workspace/dsh/bin 2>&1 | head -20
echo "== a2 =="; ls -l /workspace/dsh/a2 2>&1 | head -25
echo "== npu.lock =="; ls -ld /workspace/dsh/npu.lock 2>&1; cat /workspace/dsh/npu.lock/owner 2>&1
echo "== load =="; cat /proc/loadavg
for n in v373-ntab v552-minuse v553-a0ret v554-b0ret v561-bare ; do
  V=/workspace/dsh/variants/$n
  echo "== $n =="
  ls -1 $V 2>&1 | head -12
  echo -n "  build.done: "; cat $V/logs/build.done 2>&1 | tail -2
  echo -n "  BUILD_RC: "; cat $V/logs/build.log 2>&1 | grep -o 'BUILD_RC=[0-9]*' | tail -1
  echo -n "  install: "; ls $V/install 2>&1 | head -3
done
"""

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with lock.held("v561-survey"):
        lock.run_script_text(Q, "v561_survey.sh", timeout=300)
