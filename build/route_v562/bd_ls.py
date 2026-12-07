# -*- coding: utf-8 -*-
"""看远端 `variants/` 里已经存在的臂（别人已经编/装好的），避免重复造轮子。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

SH = r"""ls /workspace/dsh/variants
for d in bd1 bd8 bd20 bd40 bdim20 mirrorB dt0a bd2 bd12 bd24 bd48 ; do
  if [ -d /workspace/dsh/variants/$d ] ; then
    echo "-- $d"
    ls /workspace/dsh/variants/$d | head -5
    if [ -d /workspace/dsh/variants/$d/install ] ; then
      echo "   INSTALL yes"
      ls /workspace/dsh/variants/$d/install/op_api 2>/dev/null | head -3
      ls /workspace/dsh/variants/$d/install/*/vendors 2>/dev/null | head -3
    fi
  fi
done
"""


def main():
    r = _devlab.sh(SH, timeout=180)
    print((r.get("out") or "")[:4000])
    if r.get("err"):
        print("ERR", (r.get("err") or "")[:400])
    return 0


if __name__ == "__main__":
    sys.exit(main())
