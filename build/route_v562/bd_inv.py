# -*- coding: utf-8 -*-
"""盘点远端 `variants/` 里**已经装好**的探针臂：内核 md5 + install 是否存在 + host 的 SetBlockDim。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

NAMES = ["ret0", "tabonly", "p00entry", "p0proc", "p1disp", "ptil", "ptiny", "pwrite",
         "wv1", "wv64", "wvu", "wvoff", "s2u", "s2ub", "s3p", "pgath", "pgmask", "bdim20",
         "dt0a", "dt0b", "pin20", "v373-ntab", "v550", "v574"]
SH = r"""for d in %s ; do
  V=/workspace/dsh/variants/$d
  if [ -d $V ] ; then
    K=$(md5sum $V/src/op_kernel/radius.cpp 2>/dev/null | cut -c1-8)
    S=$(grep -m1 "SetBlockDim" $V/src/op_host/radius.cpp 2>/dev/null | sed "s/^ *//")
    I="no"
    if [ -d $V/install ] ; then I=$(ls $V/install/op_api/lib 2>/dev/null | head -1) ; fi
    echo "$d | k=$K | inst=$I | $S"
  fi
done"""


def main():
    r = _devlab.sh(SH % " ".join(NAMES), timeout=240)
    print((r.get("out") or "")[:5000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
