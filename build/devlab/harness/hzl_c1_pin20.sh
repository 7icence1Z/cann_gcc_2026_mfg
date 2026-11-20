#!/bin/bash
# hzl — c1 形状（m=75 K=32 D=3 fp16 n=1024）上 v373-ntab vs pin20（块数 40 vs 20）真内核对照。
# 只在 lead 点头后 kick。跑完立刻释放锁。
set +e
if [ -z "$HZ_INSIDE" ]; then
  setsid nohup env HZ_INSIDE=1 bash /workspace/dsh/scripts/hzl_c1_pin20.sh \
      > /workspace/dsh/reports/c1pin.nohup 2>&1 < /dev/null &
  sleep 3; echo "kicked (detached)"; exit 0
fi
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
S=/workspace/dsh/bin; REP=/workspace/dsh/reports
PY=/usr/local/python3.12.16/bin/python3
source $S/npu.sh
: > $REP/c1pin.log; exec >> $REP/c1pin.log 2>&1
echo "=== hzl c1-shape pin20 $(date -u +%H:%M:%S) ==="
M=75; KK=32; DD=3; RP=100
B=$S/bins/P5_c1_m75; mkdir -p $B; rm -f $B/out_*.bin
$PY $S/oracle4.py $M $KK 1024 $DD 1.0 $B fp16 > $B/o.log 2>&1
R=$(cat $B/r.txt 2>/dev/null); echo "  oracle r=$R"
npu_acquire detable_prio < /dev/null    # 排在 detable 之后也行：锁是 FIFO，拿不到就等
npu_fp
TSV=$REP/c1pin.tsv; : > $TSV
one() {  # variant rd
  local nm=$1 rd=$2 V=/workspace/dsh/variants/$1
  local I=$V/install/vendors/customize MD=$(cut -d' ' -f1 $V/MD5.txt | head -1)
  local o med mn rc vf
  o=$(VAR_NAME=$nm VAR_MD5=$MD OUTBIN=$B/out_${nm}_$rd.bin ASCEND_CUSTOM_OPP_PATH=$I LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
      timeout 900 $S/driver2 $M $KK 1024 $DD $R $RP $B fp16 2>&1)
  med=$(echo "$o"|sed -n 's/.*median=\([0-9.]*\).*/\1/p')
  mn=$(echo "$o"|sed -n 's/.*median=[0-9.]* min=\([0-9.]*\).*/\1/p')
  rc=$(echo "$o"|sed -n 's/.*RUN rc=\([0-9]*\).*/\1/p')
  vf=$(echo "$o"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p')
  echo "  $nm rd=$rd rc=$rc verify=$vf med=$med min=$mn"
  echo -e "$nm\t$rd\t$med\t$mn\t$rc\t$vf" >> $TSV
}
for rd in 1 2 3 4 5; do one v373-ntab $rd; one pin20 $rd; done
echo "--- OUTBIN 同 hash? ---"
md5sum $B/out_v373-ntab_1.bin $B/out_pin20_1.bin 2>/dev/null
npu_release
echo; echo "=== 汇总 ==="
awk -F'\t' '{s[$1]+=$3; v[$1]+=$4; n[$1]++} END{for(k in s) printf "%-10s med=%.2f min=%.2f\n", k, s[k]/n[k], v[k]/n[k]}' $TSV | sort
echo "=== hzl done $(date -u +%H:%M:%S) ==="
touch $REP/c1pin.done
