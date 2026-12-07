# -*- coding: utf-8 -*-
"""在远端 `variants/*/MD5.txt` 里找同一个内核 md5 的所有臂（判断谁是「未改 block_dim」的基线）。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

SH = r"""grep -l a50cc9e5761e0ca43097628b53e27cf6 /workspace/dsh/variants/*/MD5.txt 2>/dev/null
echo "---- block_dim 行（各臂 host 里那一行）"
for d in bd1 bd8 bd20 bd40 ; do
  echo "== $d"
  grep -n "block_dim" /workspace/dsh/variants/$d/src/op_host/radius.cpp 2>/dev/null | head -8
done
echo "---- 是否留下源码"
ls /workspace/dsh/variants/bd1/src/op_kernel/ /workspace/dsh/variants/bd1/src/op_host/ 2>/dev/null
md5sum /workspace/dsh/variants/bd1/src/op_kernel/radius.cpp
wc -c /workspace/dsh/variants/bd1/src/op_kernel/radius.cpp
"""


def main():
    r = _devlab.sh(SH, timeout=180)
    print((r.get("out") or "")[:5000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
