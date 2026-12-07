#!/bin/bash
# _v414_run.sh — compile the aclnn driver and run the 5 A/B cells
# (4 single-batch + 1 multi-batch mb, bad=-1 = cross-arm hash only).
#   $1 = rounds (default 10)   $2 = reps (default 30)
set +e
B=/workspace/dsh/builds/v414-faith
H=/workspace/dsh/harness/v414-faith
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$B/install/vendors/customize
ROUNDS=${1:-10}
REPS=${2:-30}
LOG=$H/run.log
: > "$LOG"
source /usr/local/Ascend/ascend-toolkit/set_env.sh
source "$I/bin/set_env.bash"

echo "===== 1. compile driver =====" >> "$LOG"
g++ -O2 -std=c++17 "$H/driver.cpp" -o "$H/driver" \
    -I"$AH/include" -I"$I/op_api/include" \
    -L"$I/op_api/lib" -L"$AH/lib64" \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,"$I/op_api/lib" -Wl,-rpath,"$AH/lib64" >> "$LOG" 2>&1
echo "g++ rc=$?" >> "$LOG"
stat -c %s "$H/driver" >> "$LOG" 2>&1

echo "===== 2. generated API =====" >> "$LOG"
grep -A14 aclnnRadiusFaithAGetWorkspaceSize "$I/op_api/include/aclnn_radius_faith_a.h" >> "$LOG" 2>&1

echo "===== 3. run rounds=$ROUNDS reps=$REPS =====" >> "$LOG"
export LD_LIBRARY_PATH="$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH"
export ASCEND_CUSTOM_OPP_PATH="$I:$ASCEND_CUSTOM_OPP_PATH"
for cfg in "c4 r0002" "c4 r0020" "c5 r0002" "c5 r0020" "mb r0020"; do
    set -- $cfg
    echo "----- dataset $1 radius $2 -----" >> "$LOG"
    "$H/driver" "$H/data_$1" "$2" "$ROUNDS" "$REPS" >> "$LOG" 2>&1
    echo "driver rc=$?" >> "$LOG"
done
echo "===== done =====" >> "$LOG"
touch "$H/run.done"
