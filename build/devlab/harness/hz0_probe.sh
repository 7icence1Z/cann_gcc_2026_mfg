#!/bin/bash
# hz0 — probe: npu lock interface + driver2 OUTBIN support + existing variants.
set +e
echo "===== npu.sh ====="
cat /workspace/dsh/bin/npu.sh 2>/dev/null
echo
echo "===== driver2 exists ====="
ls -l /workspace/dsh/bin/driver2 /workspace/dsh/bin/oracle4.py /workspace/dsh/bin/oracle3.py 2>&1
echo
echo "===== driver2 OUTBIN / env strings ====="
strings /workspace/dsh/bin/driver2 2>/dev/null | grep -E 'OUTBIN|VAR_NAME|VAR_MD5|verify=|mismatches=|median=|LIB ' | head -20
echo
echo "===== variants ====="
ls -d /workspace/dsh/variants/*/ 2>/dev/null | head -40
echo
echo "===== v379-c3pack uploaded ====="
ls -l /workspace/dsh/variants/v379-c3pack/ 2>&1
echo
echo "===== free space / npu-smi (timeout-wrapped) ====="
timeout 10 npu-smi info -t board -i 0 2>&1 | head -5
