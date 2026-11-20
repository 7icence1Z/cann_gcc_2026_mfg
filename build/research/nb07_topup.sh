#!/bin/bash
# nb07 — top-up: more rounds on the negative control (S3 n=320) plus repeats of S1/S2.
set +e
if [ -z "$NB7_INSIDE" ]; then
  setsid nohup env NB7_INSIDE=1 bash /workspace/dsh/scripts/nb07_topup.sh \
      > /workspace/dsh/reports/nb_topup.nohup 2>&1 < /dev/null &
  sleep 3; echo "kicked detached"; exit 0
fi
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
source $S/npu.sh
LOG=$REP/nb_topup.log
: > $LOG
exec >> $LOG 2>&1
echo "=== nb07 topup start $(date -u +%H:%M:%S) UTC ==="
npu_acquire nb-topup < /dev/null || { echo "LOCK FAIL"; exit 1; }
npu_fp
REPS=${REPS:-60}
TSV=$REP/nb_topup.tsv
printf "shape\tarm\tvariant\tround\trc\tverify\tmm\tmedian_us\tmin_us\toutmd5\n" > $TSV
arm_var() { case $1 in A) echo v373-ntab;; B) echo v381-nb1024;; C) echo v381-nb512;; esac; }

one() {  # $1 shape $2 m $3 K $4 n $5 D $6 R $7 nrounds $8 round0
  local tag=$1 M=$2 KK=$3 N=$4 DD=$5 R=$6 NR=$7 R0=$8
  local B=$S/bins/NB_${tag}
  echo "--- $tag m=$M K=$KK n=$N D=$DD r=$R rounds=$NR"
  local r arm V I o med mi vf mm rc omd5
  for r in $(seq $((R0+1)) $((R0+NR))); do
    for arm in A B C; do
      VN=$(arm_var $arm); V=/workspace/dsh/variants/$VN
      I=$V/install/vendors/customize
      o=$(VAR_NAME=$arm:$VN ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
          OUTBIN=$B/out_${arm}_t$r.bin timeout 900 $S/driver2 $M $KK $N $DD $R $REPS $B fp32 2>&1)
      med=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
      mi=$(echo "$o"|sed -n 's/.* min=\([0-9.]*\).*/\1/p')
      vf=$(echo "$o"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
      mm=$(echo "$o"|sed -n 's/.*mismatches=\([0-9-]*\/[0-9]*\).*/\1/p')
      rc=$(echo "$o"|sed -n 's/.*RUN rc=\([-0-9]*\).*/\1/p')
      omd5=$(md5sum $B/out_${arm}_t$r.bin 2>/dev/null | cut -c1-8)
      echo "  r=$r $arm rc=${rc:-NA} vf=${vf:-NA} mm=${mm:-NA} med=${med:-NA} min=${mi:-NA} out=${omd5:-none}"
      printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$tag" "$arm" "$VN" "$r" \
        "${rc:-NA}" "${vf:-NA}" "${mm:-NA}" "${med:-NA}" "${mi:-NA}" "${omd5:-none}" >> $TSV
      npu_fp
    done
  done
}

# control first (most valuable), then the two live cells
one S3 75 32 320 3 2.1600 6 3
one S1 75 32 1025 3 2.8000 3 3
one S2 800 64 2048 2 2.0000 2 3

echo
echo "=== topup summary ==="
awk -F'\t' 'NR>1{k=$1" "$2; s[k]+=$8; n[k]++; if(mn[k]==""||$9<mn[k])mn[k]=$9; v[k]=v[k]" "$8}
END{for(k in s) printf "%-4s %s  med=%.2f min=%.2f n=%d [%s]\n", substr(k,1,2), substr(k,4), s[k]/n[k], mn[k], n[k], v[k]}' $TSV | sort
awk -F'\t' 'NR>1 && ($5!="0" || $6!="PASS"){print "BAD:",$1,$2,"rc="$5,"vf="$6}' $TSV | head
echo "=== nb07 done $(date -u +%H:%M:%S) UTC ==="
npu_release
touch $REP/nb_topup.done
