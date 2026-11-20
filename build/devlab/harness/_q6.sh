echo '=== r3 (3 arms) ==='
ls /workspace/dsh/reports/ab377r3.done 2>/dev/null && echo DONE || echo RUNNING
grep -E '^   ' /workspace/dsh/reports/ab377r3.progress 2>/dev/null | tail -6
echo
echo '=== ab378 ==='
head -30 /workspace/dsh/reports/ab378.progress 2>/dev/null
echo '--- tsv ---'
cat /workspace/dsh/reports/ab378.tsv 2>/dev/null
echo '--- lock ---'
cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo 'free'
echo
echo '=== load ==='
uptime
