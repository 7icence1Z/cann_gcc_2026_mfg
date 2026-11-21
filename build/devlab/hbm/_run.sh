#!/bin/bash
# _run.sh -- compile the aclnn driver and run the cell sweep.
#   $1 = rounds (default 3)   $2 = reps (default 10)   $3 = buf MiB (default 1024)
set +e
B=/workspace/dsh/builds/hbm
H=/workspace/dsh/harness/hbm
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$B/install/vendors/customize
ROUNDS=${1:-3}
REPS=${2:-10}
BUF=${3:-1024}
LOG=$H/run.log
: > "$LOG"
source /usr/local/Ascend/ascend-toolkit/set_env.sh
source "$I/bin/set_env.bash"

echo "===== 0. concurrency probe (must be free of other bisheng / driver) =====" >> "$LOG"
uptime >> "$LOG" 2>&1
ps -e -o comm= | grep -x bisheng | wc -l >> "$LOG" 2>&1
ps -e -o comm= | grep -x driver | wc -l >> "$LOG" 2>&1

echo "===== 1. generated API =====" >> "$LOG"
ls "$I/op_api/include" >> "$LOG" 2>&1
grep -A12 aclnnHbmStreamGetWorkspaceSize "$I/op_api/include/aclnn_hbm_stream.h" >> "$LOG" 2>&1

echo "===== 2. compile driver =====" >> "$LOG"
g++ -O2 -std=c++17 "$H/driver.cpp" -o "$H/driver" \
    -I"$AH/include" -I"$I/op_api/include" \
    -L"$I/op_api/lib" -L"$AH/lib64" \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,"$I/op_api/lib" -Wl,-rpath,"$AH/lib64" >> "$LOG" 2>&1
echo "g++ rc=$?" >> "$LOG"
stat -c %s "$H/driver" >> "$LOG" 2>&1

echo "===== 3. run rounds=$ROUNDS reps=$REPS bufMiB=$BUF =====" >> "$LOG"
export LD_LIBRARY_PATH="$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH"
export ASCEND_CUSTOM_OPP_PATH="$I:$ASCEND_CUSTOM_OPP_PATH"
"$H/driver" "$ROUNDS" "$REPS" "$BUF" >> "$LOG" 2>&1
echo "driver rc=$?" >> "$LOG"
echo "===== done =====" >> "$LOG"
touch "$H/run.done"
