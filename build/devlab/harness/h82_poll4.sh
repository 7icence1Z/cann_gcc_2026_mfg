#!/bin/bash
set +e
echo "=== poll4 $(date +%H:%M:%S) ==="
tail -30 /workspace/dsh/scripts/h81.log 2>/dev/null
echo "--- procs: $(ps -ef | grep -c '[h]81_ntabdecide') ---"
