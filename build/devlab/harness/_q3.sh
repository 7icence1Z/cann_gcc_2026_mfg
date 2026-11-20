tail -26 /workspace/dsh/reports/ab377r2.progress
echo '--- tsv ---'
cat /workspace/dsh/reports/ab377r2.tsv 2>/dev/null
echo '--- state ---'
ls /workspace/dsh/reports/ab377r2.done 2>/dev/null || echo RUNNING
