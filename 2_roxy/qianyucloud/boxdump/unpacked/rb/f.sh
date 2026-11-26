# 成本分解：三个变体（v735 基线 / v742 build-only / v743 有复核无写回）× 两个密度
if [ "$1" != "--inner" ]; then
  setsid nohup bash /root/rb/f.sh --inner > /root/rb/reports/f.nohup 2>&1 < /dev/null &
  sleep 2; echo detached; exit 0
fi
set +e
export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64:/usr/local/Ascend/driver/lib64/common:/usr/local/Ascend/driver/lib64/driver
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
S=/root/rb/bin
P=/root/rb/reports/f.progress
CANNLIB=/usr/local/Ascend/cann-9.0.0/aarch64-linux/lib64
echo "=== f start $(date +%H:%M:%S) ===" > $P

# 1) 先装齐三个变体（幂等）
for VN in v735-qcells-ncby-n v742-probe-build v743-probe-nostore; do
  V=/root/rb/inst/$VN
  [ -f $V/install/vendors/customize/op_api/lib/libcust_opapi.so ] && { echo "installed $VN" >> $P; continue; }
  RUN=$(ls $V/proj/build_out/*.run 2>/dev/null | head -1)
  [ -z "$RUN" ] && { echo "MISSING RUN $VN" >> $P; continue; }
  chmod +x "$RUN"
  "$RUN" --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1
  echo "install $VN rc=$? so=$(ls $V/install/vendors/customize/op_api/lib/libcust_opapi.so 2>/dev/null | wc -l)" >> $P
done

# 2) fixture 造一次（精确 r）
cat > /root/rb/shapes.txt <<'SHAPES'
pipe_dense fp32 2 64 20000 6000 2.0
pipe_sparse fp32 2 64 20000 6000 0.126
SHAPES
while read -r TAG dt D KK NN M RR; do
  [ -z "$TAG" ] && continue
  B=/root/rb/bins/$TAG
  [ -f $B/ref.bin ] && continue
  rm -rf $B; mkdir -p $B
  python3 $S/oracle_x.py $M $KK $NN $D $RR $B $dt >> $P 2>&1
done < /root/rb/shapes.txt

# 3) 逐变体 × 逐形状
while read -r TAG dt D KK NN M RR; do
  [ -z "$TAG" ] && continue
  B=/root/rb/bins/$TAG
  RF=$(cat $B/r.txt)
  for VN in v735-qcells-ncby-n v742-probe-build v743-probe-nostore; do
    I=/root/rb/inst/$VN/install/vendors/customize
    export ASCEND_CUSTOM_OPP_PATH=$I
    export LD_LIBRARY_PATH=$I/op_api/lib:$CANNLIB:$LD_LIBRARY_PATH
    res=$($S/driver2 $M $KK $NN $D $RF 40 $B $dt 2>&1 | tr '\n' ' ')
    echo "  [$TAG r=$RF] $(printf '%-24s' $VN) $(echo "$res" | sed 's/  */ /g' | grep -o 'rc=[0-9-]*.*median=[0-9.]*' | head -1)" >> $P
  done
done < /root/rb/shapes.txt
echo "=== f done $(date +%H:%M:%S) ===" >> $P
touch /root/rb/reports/f.done
