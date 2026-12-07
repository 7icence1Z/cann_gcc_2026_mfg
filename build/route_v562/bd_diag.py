# -*- coding: utf-8 -*-
"""诊断：扫点脚本是否已上传、是否已起进程、NPU 锁在谁手上。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

SH = r"""date
echo "--- sweep script"
ls -l /workspace/dsh/scripts/_bd_sweep.sh /workspace/dsh/scripts/_bd_poll.sh /workspace/dsh/scripts/_v552_detach.sh 2>&1
echo "--- processes"
ps -ef | grep -E "_bd_sweep|driver2w" | grep -v grep | head -5
echo "--- npu lock files"
ls -la /workspace/dsh/npu* /workspace/dsh/*.lock /tmp/npu* 2>/dev/null | head -10
echo "--- npu.sh head"
head -20 /workspace/dsh/bin/npu.sh
echo "--- route_bd"
ls -l /workspace/dsh/route_bd/ 2>&1
"""


def main():
    r = _devlab.sh(SH, timeout=180)
    print((r.get("out") or "")[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
