"""Generate build/devlab/research/c6/r6_13_run.sh with the driver source inlined."""
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
drv = (HERE / "driver.cpp").read_text(encoding="utf-8").replace("\r\n", "\n")
assert "\nDREOF\n" not in drv

import os
ARGS = os.environ.get("R6_ARGS", "10 32 2048 20000 3")
tmpl = """#!/bin/bash
# r6_13 — 在 910B3 上跑真 radius 核：扫 (n,m) 网格，出每对 cycle
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=/workspace/dsh/c6/install/vendors/custom
H=/workspace/dsh/c6/harness
mkdir -p $H
source $I/bin/set_env.bash 2>/dev/null

cat > $H/driver.cpp <<'DREOF'
%sDREOF
echo "===== compile ====="
g++ -O2 -std=c++17 -ffp-contract=off $H/driver.cpp -o $H/driver \\
    -I$AH/include -I$I/op_api/include \\
    -L$I/op_api/lib -L$AH/lib64 \\
    -lcust_opapi -lnnopbase -lascendcl \\
    -Wl,-rpath,$I/op_api/lib -Wl,-rpath,$AH/lib64 2>&1 | head -30
echo "g++ rc=$? bin=$(stat -c %%s $H/driver 2>/dev/null || echo NONE) B"
echo
echo "===== run ====="
LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH \\
ASCEND_CUSTOM_OPP_PATH=$I:$ASCEND_CUSTOM_OPP_PATH \\
    $H/driver %s
echo "----- driver rc=$? -----"
""" % (drv, ARGS)
out = HERE / "r6_13_run.sh"
out.write_text(tmpl, encoding="utf-8", newline="\n")
print("wrote %s (%d B)" % (out, out.stat().st_size))
