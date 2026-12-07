"""Read-only survey of the DevLab container: what survived the restart, is the
shared driver2/a2 tree still there, is the NPU lock free, are the baseline
variants still unpacked."""
import sys

import lock

SURVEY = r"""
set +e
echo "== host =="; hostname; date '+%F %T %Z'
echo "== kernel =="; uname -r
echo "== workspace root =="; ls /workspace/dsh 2>&1 | head -30
echo
echo "== variants =="; ls -1 /workspace/dsh/variants 2>&1 | tail -25
echo
echo "== bin =="; ls -l /workspace/dsh/bin 2>&1 | head -20
echo
echo "== a2 dir =="; ls -l /workspace/dsh/a2 2>&1 | head -25
echo
echo "== npu lock =="; ls -ld /workspace/dsh/npu.lock 2>&1; cat /workspace/dsh/npu.lock/owner 2>&1
echo
echo "== load =="; cat /proc/loadavg
echo "== npu =="; timeout 10 npu-smi info 2>&1 | sed -n '1,14p'
echo
echo "== canns =="; ls -d /usr/local/Ascend/cann-* 2>&1
echo
echo "== v373/v551 dirs =="; ls -l /workspace/dsh/variants/v373-ntab 2>&1; ls -l /workspace/dsh/variants/v551-segwide 2>&1
"""

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    with lock.held("survey"):
        lock.run_script_text(SURVEY, "v552_survey.sh", timeout=300)
