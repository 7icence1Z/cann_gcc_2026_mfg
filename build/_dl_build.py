# -*- coding: utf-8 -*-
"""devlab 上顺序编译 A(v373) 与 B(v385)，装到 installA/installB。"""
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

BUILD = r"""#!/bin/bash
if [ "$1" != "bg" ]; then
  mkdir -p /workspace/dsh/ab/logs
  setsid bash /workspace/dsh/ab/build.sh bg > /workspace/dsh/ab/logs/outer.log 2>&1 &
  echo LAUNCHED
  exit 0
fi
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
L=/workspace/dsh/ab/logs
mkdir -p $L
for T in A B ; do
  P=/workspace/dsh/ab/$T
  echo "===== $T configure ====="
  rm -rf $P/build
  cmake -S $P -B $P/build -DCANNJUDGE_COMPILE_JOBS=8 > $L/cmake_$T.log 2>&1
  echo "$T configure rc=$?"
  tail -3 $L/cmake_$T.log
  echo "===== $T build ====="
  cmake --build $P/build --parallel 8 --target binary package > $L/build_$T.log 2>&1
  echo "$T build rc=$?"
  grep -nE "error:" $L/build_$T.log | head -10
  tail -4 $L/build_$T.log
  RUN=$(ls $P/build_out/*.run $P/build/*.run 2>/dev/null | head -1)
  echo "$T RUN=$RUN"
  if [ -n "$RUN" ] ; then
    bash $RUN --quiet --nox11 --install-path=/workspace/dsh/ab/install$T > $L/install_$T.log 2>&1
    echo "$T install rc=$?"
  fi
done
echo "===== BUILD ALL DONE ====="
"""

POLL = r"""#!/bin/bash
L=/workspace/dsh/ab/logs
echo "--- procs ---"
pgrep -a -f "build.sh bg" | head -3
echo "--- outer tail ---"
tail -25 $L/outer.log 2>/dev/null
echo "--- END ---"
"""


def main():
    _devlab.put_bytes(BUILD.encode(), "/workspace/dsh/ab/build.sh")
    _devlab.put_bytes(POLL.encode(), "/workspace/dsh/ab/poll.sh")
    r = _devlab.sh("bash /workspace/dsh/ab/build.sh", timeout=180)
    print("launch:", r.get("out", "").strip(), "rc", r.get("rc"))
    if r.get("err"):
        print(r["err"][:500])
    time.sleep(20)
    r = _devlab.sh("bash /workspace/dsh/ab/poll.sh", timeout=120)
    print(r.get("out", ""))


main()
