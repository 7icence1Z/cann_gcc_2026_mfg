echo '--- my A/B progress ---'
cat /workspace/dsh/reports/ab377.progress 2>/dev/null | tail -18
echo
echo '--- who else is running on this box ---'
ps -ef | grep -E 'python3|driver|sweep|bash /workspace' | grep -v grep | grep -v h84_ab4 | head -20
echo
echo '--- load ---'
uptime
echo
echo '--- npu-smi ---'
npu-smi info 2>/dev/null | head -20
echo
echo '--- locks / notes dir ---'
ls -la /workspace/dsh/ 2>/dev/null
ls -la /workspace/dsh/notes/ 2>/dev/null
