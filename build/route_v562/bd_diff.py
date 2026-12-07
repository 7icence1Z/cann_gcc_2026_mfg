# -*- coding: utf-8 -*-
"""diff 两个远端臂的 host，看 `bd1/bd8/bd20/bd40` 到底改了什么。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

SH = r"""diff -u /workspace/dsh/variants/bd1/src/op_host/radius.cpp /workspace/dsh/variants/bd40/src/op_host/radius.cpp | head -60
echo "==== bd20 vs bd1"
diff -u /workspace/dsh/variants/bd1/src/op_host/radius.cpp /workspace/dsh/variants/bd20/src/op_host/radius.cpp | head -40
echo "==== 内核与 v373 的差"
md5sum /workspace/dsh/variants/v373-ntab/src/op_kernel/radius.cpp 2>/dev/null
diff -u /workspace/dsh/variants/v373-ntab/src/op_kernel/radius.cpp /workspace/dsh/variants/bd1/src/op_kernel/radius.cpp 2>/dev/null | head -40
"""


def main():
    r = _devlab.sh(SH, timeout=180)
    print((r.get("out") or "")[:6000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
