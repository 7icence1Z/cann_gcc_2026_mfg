#!/bin/bash
# _v414_status.sh — one-line build status + tails.
B=/workspace/dsh/builds/v414-faith
if [ -f "$B/build.done" ]; then echo "STATE done"; else echo "STATE running"; fi
echo "--- build.log (last 15) ---"
tail -15 "$B/build.log" 2>/dev/null
echo "--- inst.log (last 8) ---"
tail -8 "$B/inst.log" 2>/dev/null
echo "--- install tree ---"
ls "$B/install/vendors/customize/op_api/include" 2>/dev/null | head -10
find "$B/proj/build_out" -name 'custom_opp_*.run' -o -name 'aclnn_radius_faith_*.h' 2>/dev/null | head -10
