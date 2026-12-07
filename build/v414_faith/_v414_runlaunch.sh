#!/bin/bash
# _v414_runlaunch.sh — start the driver run detached.
#   $1 = rounds   $2 = reps
H=/workspace/dsh/harness/v414-faith
R=${1:-10}
P=${2:-30}
rm -f "$H/run.done"
mkdir -p "$H"
setsid nohup bash /workspace/dsh/scripts/_v414_run.sh "$R" "$P" > "$H/launch.log" 2>&1 < /dev/null &
echo "launched pid=$! rounds=$R reps=$P"
sleep 2
tail -5 "$H/launch.log" 2>/dev/null
