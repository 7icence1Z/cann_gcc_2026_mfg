#!/bin/bash
# _run.sh -- compile the aclnn driver against the freshly installed op and run
# the cell sweep.   $1 = rounds (default 3)   $2 = reps (default 10)
set +e
B=/workspace/dsh/builds/c2ub
H=/workspace/dsh/harness/c2ub
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$B/install/vendors/customize
ROUNDS=${1:-3}
REPS=${2:-10}
LOG=$H/run.log
mkdir -p "$H"
: > "$LOG"
source /usr/local/Ascend/ascend-toolkit/set_env.sh
source "$I/bin/set_env.bash"

echo "===== 0. machine =====" >> "$LOG"
uptime >> "$LOG" 2>&1
ps -eo comm | grep -c bisheng >> "$LOG" 2>&1

echo "===== 1. generated API =====" >> "$LOG"
ls "$I/op_api/include" >> "$LOG" 2>&1
HDR=$(ls "$I"/op_api/include/aclnn_*.h 2>/dev/null | head -1)
HDRB=$(basename "$HDR")
FN=$(grep -o "aclnnStatus aclnn[A-Za-z0-9_]*GetWorkspaceSize" "$HDR" | head -1 | sed "s/aclnnStatus //; s/GetWorkspaceSize//")
echo "HDR=$HDRB  FN=$FN" >> "$LOG"
grep -A10 "GetWorkspaceSize" "$HDR" >> "$LOG" 2>&1

echo "===== 2. compile driver =====" >> "$LOG"
sed "s|__HDR__|$HDRB|g; s|__FN__|$FN|g" "$H/driver.cpp" > "$H/driver_gen.cpp"
g++ -O2 -std=c++17 "$H/driver_gen.cpp" -o "$H/driver" \
    -I"$AH/include" -I"$I/op_api/include" \
    -L"$I/op_api/lib" -L"$AH/lib64" \
    -lcust_opapi -lnnopbase -lascendcl \
    -Wl,-rpath,"$I/op_api/lib" -Wl,-rpath,"$AH/lib64" >> "$LOG" 2>&1
echo "g++ rc=$?" >> "$LOG"
stat -c %s "$H/driver" >> "$LOG" 2>&1

echo "===== 3. run rounds=$ROUNDS reps=$REPS =====" >> "$LOG"
export LD_LIBRARY_PATH="$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH"
export ASCEND_CUSTOM_OPP_PATH="$I:$ASCEND_CUSTOM_OPP_PATH"
"$H/driver" "$H/data" "$ROUNDS" "$REPS" >> "$LOG" 2>&1
echo "driver rc=$?" >> "$LOG"
echo "===== done =====" >> "$LOG"
touch "$H/run.done"
