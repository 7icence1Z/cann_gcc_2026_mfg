REP=/workspace/dsh/reports
echo '=== h9a 状态 ==='
ps -eo pid,etime,args | grep -E 'h9a_penalty' | grep -v grep | head -3
echo '--- tail ---'
tail -14 $REP/penalty.log 2>/dev/null
echo '--- tsv ---'
cat $REP/penalty.tsv 2>/dev/null | tail -8
echo
echo '=== 设备占用普查 ==='
ps -eo pid,etime,args | grep -E 'c2_ab|c2_waitagg|driver[0-9]?|driver2' | grep -v grep | head -5
echo '--- end ---'
