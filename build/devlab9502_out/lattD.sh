#!/bin/bash
# lattD.sh -- audit the k=12 all-(-1) case: golden hit count + NPU raw mismatch lines
set +e
R=/workspace/run_9502
PY=/usr/local/python3.12.16/bin/python3
TAG=${1:-v2136}
V=$R/inst/$TAG
I=$V/install/vendors/customize
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=$R/reports/${TAG}_lattD
mkdir -p $REP
LOG=$REP/lattD.log
: > $LOG
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH

B=$R/reports/v2136_lattB/bins/k12r010
cat > $REP/count.py <<'PYEOF'
import sys, numpy as np
b, m, K = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
ref = np.fromfile(b + "/ref.bin", np.int64).reshape(2, m * K)
x = np.fromfile(b + "/x.bin", np.float32)
n = x.size // 2
print("GOLDEN slots=%d hits=%d empty=%d fill=%.4f" % (m * K, int((ref[1] != -1).sum()),
      int((ref[1] == -1).sum()), (ref[1] != -1).sum() / float(m * K)))
print("GOLDEN row[0,:12]=", ref[0, :12].tolist())
print("GOLDEN id [0,:12]=", ref[1, :12].tolist())
print("GOLDEN row%12==id//K all?", bool(np.all(ref[0] == np.repeat(np.arange(m), K))))
PYEOF
$PY $REP/count.py $B 1024 12 >> $LOG 2>&1
echo "@@@ NPU RAW @@@" >> $LOG
$R/bin/driver3 1024 12 4096 2 0.1 1 $B fp32 0 >> $LOG 2>&1
echo "@@@ END @@@" >> $LOG
