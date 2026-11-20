#!/bin/bash
# h87 — A/B v373-ntab vs v377-x0cut, four groups, back-to-back per shape, UNDER THE NPU LOCK.
#   A  fp32 D=3 K=32 m=75  n in {256,1024,2048}   <- c1-like
#   B  fp16 D=3 K=32 m=75  n in {256,1024,2048}   <- c7-like
#   C  fp16 D=3 K=64 n=131072 m=3720              <- c5-like
#   D  fp32 D=2 K=64 m=40  n=4096                 <- control: DD==2 must be byte-identical
set +e
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
mkdir -p $REP
source /workspace/dsh/bin/npu.sh
npu_acquire ab-v377 > /tmp/npu.acq 2>&1 || exit 1
cat /tmp/npu.acq
echo "acquired_at=$(date +%s)"

OUT=$REP/ab377r2.tsv
PROG=$REP/ab377r2.progress
VARIANTS="v373-ntab v377-x0cut"
REPS=${REPS:-30}
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

printf "grp\tvariant\tmd5\tko\tD\tm\tK\tn\tdtype\tload\trc\tverify\tmismatches\tmedian_us\tmin_us\tmean_us\tratio_vs_base\n" > $OUT
echo "=== ab377 r2 start $(date +%H:%M:%S) ===" > $PROG
npu_fp >> $PROG

cell() {   # grp m K n D dt
  G=$1; M=$2; KK=$3; NN=$4; DD=$5; DT=$6
  B=$S/bins/ab377_${DT}_${DD}_${M}_${KK}_${NN}
  mkdir -p $B
  if [ ! -s $B/ref.bin ]; then
    /usr/local/python3.12.16/bin/python3 $S/oracle3.py $M $KK $NN $DD 2.0 $B $DT > $B/oracle.log 2>&1
  fi
  R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  echo "[G=$G $DT D=$DD m=$M K=$KK n=$NN r=$R] $(tail -1 $B/oracle.log)" >> $PROG
  base=""
  for VN in $VARIANTS; do
    V=/workspace/dsh/variants/$VN
    I=$V/install/vendors/customize
    MD5=$(cut -d' ' -f1 $V/MD5.txt)
    KO=$(md5sum $I/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | cut -c1-8 | tr '\n' ',')
    LOAD=$(cut -d' ' -f1 /proc/loadavg)
    npu_fp >> $PROG
    res=$(VAR_NAME=$VN VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I \
          LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
          timeout 600 $S/driver2 $M $KK $NN $DD $R $REPS $B $DT 2>&1)
    rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
    ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
    mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
    med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
    mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
    me=$(echo "$res" | sed -n 's/.*mean=\([0-9.]*\).*/\1/p')
    lib=$(echo "$res" | sed -n 's/^LIB aclnnRadius from //p')
    ratio=""
    if [ -n "$base" ] && [ -n "$med" ] && [ "$base" != "0" ]; then
      ratio=$(awk "BEGIN{printf \"%.3f\", $med/$base}")
    fi
    [ -z "$base" ] && base=$med
    printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
      "$G" "$VN" "$MD5" "${KO:0:8}" "$DD" "$M" "$KK" "$NN" "$DT" "$LOAD" \
      "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" "${me:-NA}" "$ratio" >> $OUT
    echo "   $VN rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA} min=${mn:-NA} ko=${KO:0:8} lib=$lib" >> $PROG
    [ "${rc:-1}" != "0" ] && echo "$res" | grep -E 'MSG:|MM ' | head -3 >> $PROG
  done
}

for n in 256 1024 2048; do cell A 75 32 $n 3 fp32; done
for n in 256 1024 2048; do cell B 75 32 $n 3 fp16; done
cell C 3720 64 131072 3 fp16
cell D 40 64 4096 2 fp32

echo "=== ab377 r2 done $(date +%H:%M:%S) ===" >> $PROG
npu_release >> $PROG
touch $REP/ab377r2.done
