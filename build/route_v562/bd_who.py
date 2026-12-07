# -*- coding: utf-8 -*-
"""看远端最近 15 分钟有哪些文件在动 —— 判断别的代理是否正在用机器。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

SH = r"""date
find /workspace/dsh -maxdepth 2 -mmin -15 -type f \( -name "*.log" -o -name "*.txt" -o -name "*.done" \) 2>/dev/null | head -20
echo "--- npu lock"
cat /workspace/dsh/bin/.npu_lock 2>/dev/null
ls -l /workspace/dsh/bin/ | head -12
"""


def main():
    r = _devlab.sh(SH, timeout=180)
    print((r.get("out") or "")[:2500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
