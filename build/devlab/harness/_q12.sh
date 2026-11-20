REP=/workspace/dsh/reports
echo '=== 进程 ==='
ps -eo pid,etime,args | grep -E 'h9c_s1s2' | grep -v grep | head -2
echo
echo '=== §1b / §1c / §2A 进度 ==='
sed -n '/c3 反查/,$p' $REP/s1s2.log 2>/dev/null | grep -vE '^FP t=' | head -70
