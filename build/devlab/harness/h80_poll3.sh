#!/bin/bash
set +e
V=/workspace/dsh/variants/v373-ntab
echo "=== poll3 $(date +%H:%M:%S) ==="
tail -40 /workspace/dsh/scripts/h78.log 2>/dev/null
echo "--- procs: $(ps -ef | grep -c '[h]78_c1c7') ---"
