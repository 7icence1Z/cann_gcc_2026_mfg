#!/bin/bash
# v439 OUTBIN 对拍：同一份 oracle 数据，两个私有 install 各跑一次，逐字节比 out。
set +e
B=/workspace/dsh/bin
D=/workspace/dsh/tl_data
mkdir -p $D
echo "===== 1. oracle (共 4 个 shape) ====="
for spec in "4097 fp32 2 64" "4097 fp16 2 64" "2049 fp32 3 64" "2048 fp32 2 64"; do
  set -- $spec; N=$1; DT=$2; DD=$3; KK=$4
  T=$D/${DT}_d${DD}_n${N}
  mkdir -p $T
  if [ ! -f $T/ref.bin ]; then
    python3 $B/oracle3.py 20 $KK $N $DD 2.0 $T $DT > $T/oracle.log 2>&1
    echo "  oracle $DT D=$DD n=$N rc=$? r=$(cat $T/r.txt 2>/dev/null)"
  else
    echo "  reuse $T"
  fi
done
echo
echo "===== 2. 两个变体各跑一遍 ====="
for V in v431-pairnb v439-tightscan; do
  I=/workspace/dsh/variants/$V/install
  MD=$(cut -d' ' -f1 /workspace/dsh/variants/$V/MD5.txt)
  source /usr/local/Ascend/ascend-toolkit/set_env.sh >/dev/null 2>&1
  source $I/vendors/customize/bin/set_env.bash >/dev/null 2>&1
  for spec in "4097 fp32 2 64" "4097 fp16 2 64" "2049 fp32 3 64" "2048 fp32 2 64"; do
    set -- $spec; N=$1; DT=$2; DD=$3; KK=$4
    T=$D/${DT}_d${DD}_n${N}
    R=$(cat $T/r.txt)
    O=$D/out_${V}_${DT}_d${DD}_n${N}.bin
    rm -f $O
    echo "--- $V $DT D=$DD n=$N r=$R"
    VAR_NAME=$V VAR_MD5=$MD OUTBIN=$O \
      LD_LIBRARY_PATH=$I/op_api/lib:/usr/local/Ascend/cann-9.2.1/aarch64-linux/lib64:$LD_LIBRARY_PATH \
      timeout 300 $B/driver2 20 $KK $N $DD $R 3 $T $DT 2>&1
  done
done
echo
echo "===== 3. OUTBIN 逐字节 ====="
for spec in "4097 fp32 2" "4097 fp16 2" "2049 fp32 3" "2048 fp32 2"; do
  set -- $spec; N=$1; DT=$2; DD=$3
  A=$D/out_v431-pairnb_${DT}_d${DD}_n${N}.bin
  Z=$D/out_v439-tightscan_${DT}_d${DD}_n${N}.bin
  if cmp -s $A $Z; then echo "  IDENTICAL $DT D=$DD n=$N  $(stat -c %s $A) B  md5=$(md5sum $A | cut -c1-32)"; else echo "  DIFF      $DT D=$DD n=$N"; cmp $A $Z; fi
done
