# 精确 r 的 A/B 支架：同一份输入、同一驱动，只变 r（密度），测 cells 臂的密度敏感性
if [ "$1" != "--inner" ]; then
  setsid nohup bash /root/rb/m.sh --inner > /root/rb/reports/m.nohup 2>&1 < /dev/null &
  sleep 2; echo detached; exit 0
fi
set +e
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VN=${VN:-v735-qcells-ncby-n}
V=/root/rb/inst/$VN
I=$V/install/vendors/customize
export ASCEND_CUSTOM_OPP_PATH=$I
export LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.0.0/aarch64-linux/lib64:$LD_LIBRARY_PATH
S=/root/rb/bin
P=/root/rb/reports/m.progress
echo "=== m start $(date +%H:%M:%S) VN=$VN ===" > $P
cat > /root/rb/shapes.txt <<'SHAPES'
pipe_dense fp32 2 64 20000 6000 2.0
pipe_sparse fp32 2 64 20000 6000 0.126
c5_sparse fp16 3 64 61440 5100 0.1
c5_dense fp16 3 64 61440 5100 0.5
SHAPES
while read -r TAG dt D KK NN M RR; do
  [ -z "$TAG" ] && continue
  B=/root/rb/bins/$TAG
  rm -rf $B; mkdir -p $B
  python3 $S/oracle_x.py $M $KK $NN $D $RR $B $dt >> $P 2>&1
  RF=$(cat $B/r.txt)
  res=$($S/driver2 $M $KK $NN $D $RF 40 $B $dt 2>&1 | tr '\n' ' ')
  echo "  [$TAG D=$D K=$KK n=$NN m=$M r=$RF $dt] $(echo "$res" | sed 's/  */ /g' | grep -o 'rc=[0-9-]*.*median=[0-9.]*' | head -1)" >> $P
done < /root/rb/shapes.txt
echo "=== m done $(date +%H:%M:%S) ===" >> $P
touch /root/rb/reports/m.done
