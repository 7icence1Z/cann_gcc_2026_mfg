REP=/workspace/dsh/reports
echo '=== 链条进度 ==='
ps -eo pid,etime,args | grep h9l_chain | grep -v grep | head -2
echo
grep -v '^$' $REP/l_chain.log 2>/dev/null | tail -30
echo
echo '=== §P 扫格 ==='
cat $REP/p_sweep.tsv 2>/dev/null
echo
echo '=== L ==='
cat $REP/l_mirror.tsv 2>/dev/null | tail -20
