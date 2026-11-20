echo '=== ab378 ==='
cat /workspace/dsh/reports/ab378.progress 2>/dev/null | grep -E 'G=|rc=|STOP|VERDICT'
echo '--- state ---'
ls /workspace/dsh/reports/ab378.stopped 2>/dev/null && echo STOPPED
ls /workspace/dsh/reports/ab378.done 2>/dev/null && echo DONE || echo RUNNING
echo '--- tsv ---'
cat /workspace/dsh/reports/ab378.tsv 2>/dev/null | cut -f1,2,7,8,9,10,12,13,14,15,17,18,19
