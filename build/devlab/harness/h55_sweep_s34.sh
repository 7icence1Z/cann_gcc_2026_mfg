#!/bin/bash
# h55 — sweep S3 (UB fill level) + S4 (preceding scalar table fill)
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source /workspace/dsh/harness/repro/sweep_lib.sh
echo "===== S3: UB fill (pad KB allocated before the table buffer), bdim=20 ====="
for p in 0 32 64 128 160; do R 0 2048 64 $p 20 0; done
for p in 0 32 64 128 160; do R 1 2048 64 $p 20 0; done

echo
echo "===== S4: preceding scalar fill of 2nd table (exactly the real prologue) ====="
for m in 0 1 2 3; do R $m 2048 64 0 20 1; done
echo "--- S3+S4 done ---"
