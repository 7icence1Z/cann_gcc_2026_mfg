#!/bin/bash
# h74 — write-end slope: fix m, n, D; sweep K.  Every slot (hit or empty) costs 2 guarded
#   NOTE: the slope is a COMPOSITE per-slot cost (write-back + empty-slot tail fill),
#         not a pure GM-store cost.  Intercept = scan + fixed overhead at that n.
#       8 B scalar GM stores in v373's RadiusPut, so total write bytes = 16*m*K.
#       slope(median vs m*K) = us per slot written;  intercept = scan + fixed cost.
set +e
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
VN=${VN:-v373-ntab}
V=/workspace/dsh/variants/$VN
I=$V/install/vendors/customize
MD5=$(cut -d' ' -f1 $V/MD5.txt)
# The op_api stub is identical across variants; the kernel-bearing library is this one.
KM=$(md5sum $V/install/vendors/customize/op_impl/ai_core/tbe/op_tiling/lib/linux/aarch64/libcust_opmaster_rt2.0.so 2>/dev/null | cut -d' ' -f1)
KO=$(md5sum $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null | cut -c1-32 | tr '\n' ',')
mkdir -p $REP $S/bins
OUT=$REP/ksweep_$VN.tsv
PROG=$REP/ksweep.progress
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null

printf "variant\tmd5\tkmd5\tkod5\tD\tm\tK\tn\tdtype\tslots\tactual_r\trc\tverify\tmismatches\tmedian_us\tmin_us\tmean_us\n" > $OUT
echo "=== ksweep $VN start $(date +%H:%M:%S) ===" > $PROG
echo "=== identity: md5=$MD5 opmaster=$KM kernel_o=$KO ===" >> $PROG

one() {
  m=$1; K=$2; n=$3; D=$4; dt=$5
  B=$S/bins/${VN}_${dt}_${D}_${m}_${K}_${n}
  mkdir -p $B
  o=$(/usr/local/python3.12.16/bin/python3 $S/oracle3.py $m $K $n $D 2.0 $B $dt 2>&1 | tail -1)
  R=$(cat $B/r.txt 2>/dev/null || echo 2.0)
  res=$(VAR_NAME=$VN VAR_MD5=$MD5 \
        ASCEND_CUSTOM_OPP_PATH=$I \
        LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
        timeout 300 $S/driver2 $m $K $n $D $R 30 $B $dt 2>&1)
  rc=$(echo "$res" | sed -n 's/.*RUN rc=\([0-9-]*\).*/\1/p')
  ver=$(echo "$res" | sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  mm=$(echo "$res" | sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')
  med=$(echo "$res" | sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  mn=$(echo "$res" | sed -n 's/.*min=\([0-9.]*\).*/\1/p')
  me=$(echo "$res" | sed -n 's/.*mean=\([0-9.]*\).*/\1/p')
  printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" \
    "$VN" "$MD5" "$KM" "$KO" "$D" "$m" "$K" "$n" "$dt" "$((m*K))" "$R" "${rc:-NA}" "${ver:-NA}" "${mm:-NA}" "${med:-NA}" "${mn:-NA}" "${me:-NA}" >> $OUT
  echo "[$dt D=$D m=$m K=$K n=$n slots=$((m*K))] rc=${rc:-NA} ${ver:-NA} mm=${mm:-NA} med=${med:-NA} min=${mn:-NA}" >> $PROG
  echo "   $o" >> $PROG
  [ "${rc:-1}" != "0" ] && echo "$res" | grep -E 'MSG:' | head -2 >> $PROG
}

echo "--- A: K sweep at m=20 n=2048 D=3 fp32 ---" >> $PROG
for K in 8 16 32 64 128; do one 20 $K 2048 3 fp32; done
echo "--- B: dtype check (same shape, fp16) ---" >> $PROG
for K in 16 128; do one 20 $K 2048 3 fp16; done
echo "--- C: n=256 control (scan cost should drop, write cost identical) ---" >> $PROG
one 20 32 256 3 fp32
one 20 128 256 3 fp32

echo "=== ksweep done $(date +%H:%M:%S) ===" >> $PROG
touch $REP/ksweep.done
