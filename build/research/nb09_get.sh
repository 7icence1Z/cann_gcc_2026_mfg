set +e
grep -E "^--- S" /workspace/dsh/reports/nb_sweep.log
echo "== done markers =="; ls -l /workspace/dsh/reports/nb_sweep.done /workspace/dsh/reports/nb_topup.done 2>&1
echo "== topup summary =="; tail -12 /workspace/dsh/reports/nb_topup.log
echo "== lock =="; ls -d /workspace/dsh/npu.lock 2>&1
