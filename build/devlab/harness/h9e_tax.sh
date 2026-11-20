#!/bin/bash
# h9e — 判定机税的可复现性
#  E1: 旧 v378(+5.73 KB, 固定 2048 模板, 无 payload 门) vs 新 v378b(+1.99 KB, tch 收缩 + p6need>=512) vs v373
#      同一格 c1-like（fp32 D=3 m=75 K=32 n=1024 dense），同锁交替 10 轮，reps=30 取 min
#  E2: 复核 §1c 的 fill=0.6 倒挂（v378b 1093 vs v373 555）是不是真悬崖
set +e
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
source /workspace/dsh/bin/npu.sh
: > $REP/e1e2.log
exec >> $REP/e1e2.log 2>&1
echo "=== h9e start $(date -u +%H:%M:%S) ==="
ls -d /workspace/dsh/variants/*/install > /dev/null 2>&1 && ls -d /workspace/dsh/variants/v37*/install
npu_acquire e1e2 < /dev/null
npu_fp

run() { # arm m K n D dt fill reps
  local arm=$1 M=$2 KK=$3 NN=$4 DD=$5 DT=$6 FL=$7 RS=$8
  local B=$S/bins/s1_${DT}_${DD}_${M}_${KK}_${NN}_${FL}
  mkdir -p $B
  [ -s $B/ref.bin ] || /usr/local/python3.12.16/bin/python3 $S/oracle4.py $M $KK $NN $DD 0.0 $B $DT $FL > $B/o.log 2>&1
  local R=$(cat $B/r.txt 2>/dev/null)
  [ -z "$R" ] && { echo "NA NA NA NA"; return; }
  local V
  case $arm in
    v373) V=/workspace/dsh/variants/v373-ntab ;;
    v378) V=/workspace/dsh/variants/v378-p6tail ;;
    *)    V=/workspace/dsh/variants/v378b-p6tail ;;
  esac
  local I=$V/install/vendors/customize
  local MD5=$(cut -d' ' -f1 $V/MD5.txt)
  local res=$(VAR_NAME=$arm VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I \
        LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
        timeout 900 $S/driver2 $M $KK $NN $DD $R $RS $B $DT 2>&1)
  echo "$(echo "$res"|sed -n 's/.*min=\([0-9.]*\).*/\1/p') $(echo "$res"|sed -n 's/.*median=\([0-9.]*\).*/\1/p') $(echo "$res"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p') $(echo "$res"|sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')"
}

echo
echo '########## E1  三臂同格（c1-like, ~20 µs, reps=30） ##########'
for r in 1 2 3 4 5 6 7 8 9 10; do
  line="r=$r"
  for arm in v373 v378 v378b; do
    o=$(run $arm 75 32 1024 3 fp32 1.0 30)
    line="$line | $arm: $o"
  done
  echo "$line"
  npu_fp
done

echo
echo '########## E2  fill=0.6 倒挂复核（m=16000 K=32 n=2048 D=2 fp32） ##########'
for t in 1 2 3; do
  a=$(run v373 16000 32 2048 2 fp32 0.6 30)
  b=$(run v378b 16000 32 2048 2 fp32 0.6 30)
  echo "try=$t  v373: $a   v378b: $b"
  npu_fp
done
echo '--- 顺带 fill=0.4 / 0.8 ---'
for fl in 0.8 0.4; do
  a=$(run v373 16000 32 2048 2 fp32 $fl 30)
  b=$(run v378b 16000 32 2048 2 fp32 $fl 30)
  echo "fill=$fl  v373: $a   v378b: $b"
  npu_fp
done
npu_release
echo "=== h9e done $(date -u +%H:%M:%S) ==="
