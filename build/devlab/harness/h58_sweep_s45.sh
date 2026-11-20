#!/bin/bash
# h58 — S4 (preceding scalar table fill) + S5 (table length)
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source /workspace/dsh/harness/repro/sweep_lib.sh
echo "===== S4: 2nd table scalar-filled first, exactly like the real prologue ====="
for m in 0 1 2 3; do R $m 2048 64 0 20 1; done
echo
echo "===== S5: table length (mode 1 = CreateVecIndex) ====="
for n in 8 64 256 1024 2048; do R 1 $n 64 0 20 0; done
echo "done"
