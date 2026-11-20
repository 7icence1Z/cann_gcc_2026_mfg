set +e
echo "== date =="; date -u +%H:%M:%S
ps -eo pid,etime,args | grep -E "nb07|driver2" | grep -v grep | head -3
echo "== topup tsv =="; cat /workspace/dsh/reports/nb_topup.tsv 2>/dev/null
echo "== topup log tail =="; tail -20 /workspace/dsh/reports/nb_topup.log 2>/dev/null
