# -*- coding: utf-8 -*-
"""读远端若干变体目录的 MD5.txt（判断哪些臂共用同一个内核 ⇒ 只是 block_dim 不同）。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

NAMES = ["bd1", "bd8", "bd20", "bd40", "bdim20", "mirrorB", "mirrorC", "dt0a", "dt0b"]
SH = "for d in %s ; do echo \"== $d\" ; cat /workspace/dsh/variants/$d/MD5.txt 2>/dev/null | head -8 ; "
SH += "ls /workspace/dsh/variants/$d/install 2>/dev/null | head -3 ; done"


def main():
    r = _devlab.sh(SH % " ".join(NAMES), timeout=180)
    print((r.get("out") or "")[:4000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
