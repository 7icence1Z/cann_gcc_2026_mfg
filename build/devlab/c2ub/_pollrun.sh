#!/bin/bash
set +e
H=/workspace/dsh/harness/c2ub
if [ -f "$H/run.done" ]; then echo "DONE yes"; else echo "DONE no"; fi
echo "run_log_lines=$(wc -l < "$H/run.log")"
echo "--- run.log ---"
cat "$H/run.log"
echo "--- nohup ---"
tail -5 "$H/nohup.log"
