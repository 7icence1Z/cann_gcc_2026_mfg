#!/bin/bash
# nb11 — order-bias control: run the SAME cells with the arm order REVERSED (C,B,A),
#        reading r from the oracle's r.txt so the ref matches.
set +e
if [ -z "$NB11_INSIDE" ]; then
  setsid nohup env NB11_INSIDE=1 bash /workspace/dsh/scripts/nb11_order.sh \
      > /workspace/dsh/reports/nb_order.nohup 2>&1 < /dev/null &
  sleep 3; echo "kicked detached"; exit 0
fi
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
source $S/npu.sh
LOG=$REP/nb_order.log
: > $LOG
exec >> $LOG 2>&1
echo "=== nb11 order-check start $(date -u +%H:%M:%S) UTC ==="
npu_acquire nb-order < /dev/null || { echo "LOCK FAIL"; exit 1; }
npu_fp
TSV=$REP/nb_order.tsv
printf "shape\tarm\torder\tr\tverify\tmm\tmedian_us\tmin_us\toutmd5\n" > $TSV
arm_var() { case $1 in A) echo v373-ntab;; B) echo v381-nb1024;; C) echo v381-nb512;; esac; }

one() {  # $1 shape $2 order-string
  local tag=$1 ORD=$2
  local B=$S/bins/NB_${tag}
  local R; R=$(cat $B/r.txt)
  echo "--- $tag reversed order=$ORD r=$R"
  local pos=0 arm V I VN o med mi vf mm omd5
  for arm in $ORD; do
    pos=$((pos+1))
    VN=$(arm_var $arm); V=/workspace/dsh/variants/$VN; I=$V/install/vendors/customize
    o=$(VAR_NAME=$arm:$VN ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
        OUTBIN=$B/out_${arm}_ord$pos.bin timeout 900 $S/driver2 \
        $M $KK $N $DD $R $REPS $B fp32 2>&1)
    med=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
    mi=$(echo "$o"|sed -n 's/.* min=\([0-9.]*\).*/\1/p')
    vf=$(echo "$o"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
    mm=$(echo "$o"|sed -n 's/.*mismatches=\([0-9-]*\/[0-9]*\).*/\1/p')
    omd5=$(md5sum $B/out_${arm}_ord$pos.bin 2>/dev/null | cut -c1-8)
    echo "  pos=$pos $arm rc=$(echo "$o"|sed -n 's/.*RUN rc=\([-0-9]*\).*/\1/p') vf=${vf:-NA} mm=${mm:-NA} med=${med:-NA} min=${mi:-NA} out=${omd5:-none}"
    printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$tag" "$arm" "$pos" "$R" "${vf:-NA}" "${mm:-NA}" \
      "${med:-NA}" "${mi:-NA}" "${omd5:-none}" >> $TSV
    npu_fp
  done
}

M=800; KK=64; N=2048; DD=2; REPS=60
one S2 "C B A"
one S2 "C B A"
M=75; KK=32; N=1025; DD=3; REPS=60
one S1 "C B A"
one S1 "C B A"
echo "=== nb11 done $(date -u +%H:%M:%S) UTC ==="
npu_release
touch $REP/nb_order.done
