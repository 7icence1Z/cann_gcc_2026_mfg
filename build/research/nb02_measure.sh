#!/bin/bash
# nb02 — three-arm NB sweep on the real machine.
#   A = v373-ntab (NB=2048)   B = v381-nb1024 (NB=1024)   C = v381-nb512 (NB=512)
#   shapes: S1 n=1025 (m=75 K=32 D=3)   S2 n=2048 (m=800 K=64 D=2)   S3 n=320 (m=75 K=32 D=3)
#   3 rounds x 60 reps, interleaved A,B,C,A,B,C ... ; OUTBIN kept for md5 cross-check.
set +e
if [ -z "$NB_INSIDE" ]; then
  mkdir -p /workspace/dsh/reports
  setsid nohup env NB_INSIDE=1 bash /workspace/dsh/scripts/nb02_measure.sh \
      > /workspace/dsh/reports/nb_sweep.nohup 2>&1 < /dev/null &
  sleep 4
  echo "kicked detached"; ps -eo pid,etime,args | grep nb02_measure | grep -v grep | head -2
  exit 0
fi

AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin
REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
source $S/npu.sh
LOG=$REP/nb_sweep.log
: > $LOG
exec >> $LOG 2>&1
echo "=== nb02 sweep start $(date -u +%H:%M:%S) UTC ==="
npu_acquire nb-sweep < /dev/null || { echo "LOCK FAIL"; exit 1; }
npu_fp
REPS=${REPS:-60}; ROUNDS=${ROUNDS:-3}
TSV=$REP/nb_sweep.tsv
printf "shape\tarm\tvariant\tmd5\tround\trc\tverify\tmm\tmedian_us\tmin_us\toutmd5\n" > $TSV

arm_var() { case $1 in A) echo v373-ntab;; B) echo v381-nb1024;; C) echo v381-nb512;; esac; }

one_shape() {   # $1 shape $2 m $3 K $4 n $5 D $6 rtarget
  local tag=$1 M=$2 KK=$3 N=$4 DD=$5 RT=$6
  local B=$S/bins/NB_${tag}; mkdir -p $B
  rm -f $B/ref.bin $B/x.bin $B/y.bin $B/out_*.bin
  $PY $S/oracle3.py $M $KK $N $DD $RT $B fp32 > $B/o.log 2>&1
  local R; R=$(cat $B/r.txt 2>/dev/null)
  if [ -z "$R" ]; then echo "$tag ORACLE FAIL"; head -5 $B/o.log; return 1; fi
  echo "--- $tag m=$M K=$KK n=$N D=$DD -> r=$R | $(head -1 $B/o.log)"
  local r arm V I MD o med mi vf mm rc omd5
  for r in $(seq 1 $ROUNDS); do
    for arm in A B C; do
      VN=$(arm_var $arm); V=/workspace/dsh/variants/$VN
      I=$V/install/vendors/customize; MD=$(cut -d' ' -f1 $V/MD5.txt)
      o=$(VAR_NAME=$arm:$VN VAR_MD5=$MD ASCEND_CUSTOM_OPP_PATH=$I \
          LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 OUTBIN=$B/out_${arm}_$r.bin \
          timeout 900 $S/driver2 $M $KK $N $DD $R $REPS $B fp32 2>&1)
      med=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
      mi=$(echo "$o"|sed -n 's/.* min=\([0-9.]*\).*/\1/p')
      vf=$(echo "$o"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
      mm=$(echo "$o"|sed -n 's/.*mismatches=\([0-9-]*\/[0-9]*\).*/\1/p')
      rc=$(echo "$o"|sed -n 's/.*RUN rc=\([-0-9]*\).*/\1/p')
      omd5=$(md5sum $B/out_${arm}_$r.bin 2>/dev/null | cut -c1-8)
      echo "  r=$r $arm($VN) rc=${rc:-NA} verify=${vf:-NA} mm=${mm:-NA} med=${med:-NA} min=${mi:-NA} out=${omd5:-none}"
      printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
        "$tag" "$arm" "$VN" "$MD" "$r" "${rc:-NA}" "${vf:-NA}" "${mm:-NA}" \
        "${med:-NA}" "${mi:-NA}" "${omd5:-none}" >> $TSV
      [ "${rc:-1}" != "0" ] && echo "$o" | grep -E 'MSG:|MM ' | head -3
      echo "$o" | grep -E '^LIB ' | head -1
      npu_fp
    done
  done
}

# order: the two discriminating shapes first, negative control last
one_shape S1 75 32 1025 3 2.5
one_shape S2 800 64 2048 2 2.0
one_shape S3 75 32 320 3 2.5

echo
echo "=== summary: median-of-rounds (median_us) / min-of-rounds ==="
awk -F'\t' 'NR>1 && $9!="NA" {k=$1" "$2; s[k]+=$9; n[k]++; if(mn[k]==""||$10<mn[k])mn[k]=$10}
END{for(k in s) printf "%-6s %s  med=%.2f  min=%.2f  (n=%d)\n", substr(k,1,index(k," ")-1), substr(k,index(k," ")+1), s[k]/n[k], mn[k], n[k]}' $TSV | sort
echo
echo "=== verify / rc check ==="
awk -F'\t' 'NR>1 && ($6!="0" || $7!="PASS"){print "BAD:",$1,$2,"rc="$6,"verify="$7,"mm="$8}' $TSV | head -20
echo "(empty above = all runs rc=0 verify=PASS)"
echo
echo "=== OUTBIN md5 per shape (must be identical across arms) ==="
for t in S1 S2 S3; do
  echo "-- $t"
  for a in A B C; do
    echo -n "   $a: "; md5sum $S/bins/NB_$t/out_${a}_*.bin 2>/dev/null | awk '{print $1}' | sort | uniq -c | tr '\n' ' '; echo
  done
done
echo "=== nb02 sweep done $(date -u +%H:%M:%S) UTC ==="
npu_release
touch $REP/nb_sweep.done
