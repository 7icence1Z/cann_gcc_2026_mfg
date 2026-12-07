set +e
D=/workspace/dsh/wr/ab/cl_c4like_bdenv
echo "=== 日志数 $(ls $D/*.log 2>/dev/null | wc -l) / 运行中 driver3 $(ps -ef | grep -c '[d]river3') ==="
for f in $D/*.log; do
  b=$(basename $f .log)
  run=$(grep -m1 '^RUN ' $f | sed 's/ mismatches=.*//')
  tm=$(grep -m1 '^TIMING ' $f)
  echo "ROW $b | $run | $tm"
done
echo "=== BDENV 样本 ==="
grep -h '^\[BDENV\]' $D/*.log | head -3
