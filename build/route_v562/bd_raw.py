# -*- coding: utf-8 -*-
"""读扫点原始日志：已完成 tag 数 + 末尾若干行。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

SH = r"""D=/workspace/dsh/route_bd
echo "--- tags"
grep -c "^@@ tag=" $D/raw.txt 2>/dev/null
echo "--- last 16"
tail -16 $D/raw.txt 2>/dev/null
echo "--- log tail"
tail -3 $D/bd.log 2>/dev/null
"""


def main():
    r = _devlab.sh(SH, timeout=180)
    print((r.get("out") or "")[:2500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
