# -*- coding: utf-8 -*-
"""看远端扫点的进度：日志尾、已完成 tag 数、done 标记。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

SH = r"""D=/workspace/dsh/route_bd
echo "--- log"
tail -4 $D/bd.log 2>&1
echo "--- tags done"
grep -c TAGDONE $D/raw.txt 2>/dev/null
echo "--- last tag"
grep TAGDONE $D/raw.txt 2>/dev/null | tail -2
echo "--- done marker"
ls $D/bd.done 2>&1
"""


def main():
    r = _devlab.sh(SH, timeout=180)
    print((r.get("out") or "")[:1500])
    if r.get("err"):
        print("ERR", (r.get("err") or "")[:200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
