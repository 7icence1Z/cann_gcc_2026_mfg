#!/bin/bash
# h93 — v378-p6tail vs v373-ntab, under the NPU lock.
#   P1  c6-like  fp32 D=2 m=20000 K=32 n=2048  sparse (fill~0.15%)  expect ~1.96x
#   P2  c6-like  same, dense (fill=1.0 => all K slots full)        expect ~1.03x, MUST NOT invert
#   P3  DD==2 control fp32 D=2 m=40 K=64 n=4096  (kk>=64 => gate off) = byte-identical + same time
#   P4  c1-like  fp32 D=3 m=75 K=32 n sweep {320,512,768,1024,1536,2048,4096,8192,16384}
#   P5  c7-like  fp16 D=3 m=75 K=32 n sweep (same list)
# P4/P5 pin down the real c1/c7 `n`: the table-build term 2*min(NB,n) is linear below n=2048 and
# flat above, so the knee of the time-vs-n curve is the fingerprint.
set +e
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
mkdir -p $REP
source /workspace/dsh/bin/npu.sh
npu_acquire ab-v378 > /tmp/npu.acq 2>&1 || exit 1
cat /tmp/npu.acq

OUT=$REP/ab378.tsv
PROG=$REP/ab378.progress
VARIANTS="v373-ntab v378-p6tail"
REPS=${REPS:-30}
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

printf "grp\tvariant\tmd5\tko\tD\tm\tK\tn\tdtype\tfill\trc\tverify\tmismatches\tmedian_us\tmin_us\tmean_us\tratio_med\tratio_min\toutmd5\n" > $OUT
echo "=== ab378 start $(date +%H:%M:%S) ===" > $PROG
npu_fp >> $PROG

FAILS=0
cell() {   # grp m K n D dt fill
  G=$1; M=$2; KK=$3; NN=$4; DD=$5; DT=$6; FL=$7
  B=$S/bins/v378_${DT}_${DD}_${M}_${KK}_${NN}_${FL}
  mkdir -p $B
  if [ ! -s $B/ref.bin ]; then
    /usr/local/python3.12.16/bin/python3 $S/oracle4.py $M $KK $NN $DD 0.0 $B $DT $FL > $B/oracle.log 2>&1
  fi
  R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  echo "[G=$G $DT D=$DD m=$M K=$KK n=$NN fill=$FL r=$R] $(tail -1 $B/oracle.log)" >> $PROG
  bm=""; bn=""
  for VN in $VARIANTS; do
    V=/workspace/dsh/variants/$VN
    I=$V/install/vendors/customize
    MD5=$(cut -d' ' -f1 $V/MD5.txt)
    KO=$(md5sum $I/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | cut -c1-8 | tr '\n' ',')
    OMD5="-"
    npu_fp >> $PROG
    res=$(VAR_NAME=$VN VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I \
          LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 OUTBIN=$B/out_$VN.bin \
          timeout 900 $S/driver2 $M $KK $NN $DD $R $REPS $B $DT 2>&1)
    rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
    ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
    mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
    med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
    mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
    me=$(echo "$res" | sed -n 's/.*mean=\([0-9.]*\).*/\1/p')
    [ -s $B/out_$VN.bin ] && OMD5=$(md5sum $B/out_$VN.bin | cut -c1-8)
    rmed=""; rmin=""
    if [ -n "$bm" ] && [ -n "$med" ]; then rmed=$(awk "BEGIN{printf \"%.3f\", $med/$bm}"); fi
    if [ -n "$bn" ] && [ -n "$mn" ];  then rmin=$(awk "BEGIN{printf \"%.3f\", $mn/$bn}");  fi
    [ -z "$bm" ] && { bm=$med; bn=$mn; }
    printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
      "$G" "$VN" "$MD5" "${KO:0:8}" "$DD" "$M" "$KK" "$NN" "$DT" "$FL" \
      "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" "${me:-NA}" "$rmed" "$rmin" "$OMD5" >> $OUT
    echo "   $VN rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA}/x${rmed:-1} min=${mn:-NA}/x${rmin:-1} out=$OMD5" >> $PROG
    [ "${rc:-1}" != "0" ] && echo "$res" | grep -E 'MSG:|MM ' | head -3 >> $PROG
    if [ "${ver:-PASS}" = "FAIL" ]; then
      echo "$res" | grep -E '^MM ' | head -40 >> $PROG
      # v378 carries DataCopyPad UB->GM in its tail-fill: any mismatch is a silent
      # 32 B block loss (the v376 failure mode), which is fatal for the whole package.
      [ "$VN" = "v378-p6tail" ] && FAILS=$((FAILS + 1))
    fi
  done
}

# ---- P0: byte verdict FIRST.  v376 died here (80/4800 and 84/4800, got=0 want=-1,
#      grouped in 4-slot 32 B blocks).  If v378 reproduces that, stop and report.
cell P0a 75 32 2048 3 fp32 1.0
cell P0b 75 32 2048 3 fp16 1.0
if [ $FAILS -ne 0 ]; then
  echo "### STOP after P0a/P0b: $FAILS cell(s) with mismatch — v378 loses 32B blocks" >> $PROG
  npu_release >> $PROG; touch $REP/ab378.stopped; exit 0
fi
# P0c doubles as the P1 timing cell (sparse, the brightest expected gain).
cell P0c 20000 32 2048 2 fp32 0.0015
if [ $FAILS -ne 0 ]; then
  echo "### STOP after P0c: mismatch only at large m — report, do not time P2+" >> $PROG
  npu_release >> $PROG; touch $REP/ab378.stopped; exit 0
fi
echo "### P0 VERDICT: all three cells mismatches=0 — proceeding to timing" >> $PROG

cell P2 20000 32 2048 2 fp32 1.0
cell P3 40 64 4096 2 fp32 1.0
for n in 256 320 512 768 1024 1536 2048 4096 8192 16384; do cell P4 75 32 $n 3 fp32 1.0; done
for n in 256 320 512 768 1024 1536 2048 4096 8192 16384; do cell P5 75 32 $n 3 fp16 1.0; done

echo "=== ab378 done $(date +%H:%M:%S) ===" >> $PROG
npu_release >> $PROG
touch $REP/ab378.done
