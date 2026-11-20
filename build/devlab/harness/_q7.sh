echo '===== 1. every process that could be touching the NPU ====='
ps -eo pid,etime,etime,args | grep -E 'driver|aclnn|radius|sweep|opc.py|ascendc' | grep -v grep
echo
echo '===== 2. r3: is the C arm hung? ====='
tail -4 /workspace/dsh/reports/ab377r3.progress
echo "--- driver2 children of h89 (etime = how long they have run) ---"
ps -eo pid,etime,args | grep 'driver2' | grep -v grep
echo
echo '===== 3. lock ====='
cat /workspace/dsh/npu.lock/owner 2>/dev/null || echo free
echo
echo '===== 4. who launched what (bash scripts under /workspace/dsh) ====='
ps -eo pid,ppid,etime,args | grep -E 'bash /workspace/dsh/scripts' | grep -v grep
echo
echo '===== 5. load / npu ====='
uptime
npu-smi info 2>/dev/null | sed -n '1,12p'
