set +e
echo "== date =="; date -u +%H:%M:%S
ps -eo pid,etime,args | grep -E "nb11|driver2" | grep -v grep | head -2
echo "== order tsv =="; cat /workspace/dsh/reports/nb_order.tsv 2>/dev/null
echo "== log tail =="; tail -8 /workspace/dsh/reports/nb_order.log 2>/dev/null
