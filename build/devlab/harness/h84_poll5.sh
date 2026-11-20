#!/bin/bash
set +e
echo "=== poll5 $(date +%H:%M:%S) ==="
tail -26 /workspace/dsh/scripts/h83.log 2>/dev/null
echo "--- procs: $(ps -ef | grep -c '[h]83_ntab2') ---"
