#!/bin/bash
# h9c — §1 形状反查（c6=592.768 / c3=92.935）+ §2A 冷热分离
#   §1 用 dense 档 m-ladder 定位官方 µs，并报该 shape 的每核空槽 p6need
#   §2A 判"体积税是不是冷启动": reps=1(冷) vs reps=30(热)，同锁交替
set +e
S=/workspace/dsh/bin
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
REP=/workspace/dsh/reports
source /workspace/dsh/bin/npu.sh
LOG=$REP/s1s2.log
: > $LOG
exec >> $LOG 2>&1
echo "=== h9c start $(date -u +%H:%M:%S) ==="
ps -eo pid,etime,args | grep -E 'c2_ab|c2_waitagg|driver[0-9]?|driver2' | grep -v grep | head -5
echo '--- census end ---'
npu_acquire s1s2 < /dev/null
npu_fp

V373=/workspace/dsh/variants/v373-ntab
V378=/workspace/dsh/variants/v378b-p6tail

run() {  # arm m K n D dt fill reps -> echoes "min med ver mm"
  local arm=$1 M=$2 KK=$3 NN=$4 DD=$5 DT=$6 FL=$7 RS=$8
  local B=$S/bins/s1_${DT}_${DD}_${M}_${KK}_${NN}_${FL}
  mkdir -p $B
  if [ ! -s $B/ref.bin ]; then
    /usr/local/python3.12.16/bin/python3 $S/oracle4.py $M $KK $NN $DD 0.0 $B $DT $FL > $B/o.log 2>&1
  fi
  local R=$(cat $B/r.txt 2>/dev/null)
  [ -z "$R" ] && { echo "NA NA NA NA"; return; }
  local V=$V373; [ "$arm" = "v378b" ] && V=$V378
  local I=$V/install/vendors/customize
  local MD5=$(cut -d' ' -f1 $V/MD5.txt)
  local res=$(VAR_NAME=$arm VAR_MD5=$MD5 ASCEND_CUSTOM_OPP_PATH=$I \
        LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
        timeout 900 $S/driver2 $M $KK $NN $DD $R $RS $B $DT 2>&1)
  echo "$(echo "$res"|sed -n 's/.*min=\([0-9.]*\).*/\1/p') $(echo "$res"|sed -n 's/.*median=\([0-9.]*\).*/\1/p') $(echo "$res"|sed -n 's/.*verify=\([A-Z]*\).*/\1/p') $(echo "$res"|sed -n 's/.*mismatches=\([0-9-]*\).*/\1/p')"
}

echo
echo '############ §1a  c6 反查：官方 592.768 µs（fp32 D=2 K=32 dense） ############'
echo 'm  | min | med | p6need(每核空槽, dense=0)'
for m in 4000 8000 12000 16000 20000; do
  r=$(run v373 $m 32 2048 2 fp32 1.0 30)
  echo "m=$m  $r   p6need=0(dense)"
  npu_fp
done

echo
echo '############ §1b  c3 反查：官方 92.935 µs（fp16 D=2 K=64 dense） ############'
for m in 400 800 1600 3200; do
  r=$(run v373 $m 64 4096 2 fp16 1.0 30)
  echo "m=$m  $r"
  npu_fp
done

echo
echo '############ §1c  同一 shape 的 fill ladder（判甲/乙） ############'
echo 'm=16000 K=32 n=2048 D=2 fp32：两臂各档'
for fl in 1.0 0.6 0.3 0.145; do
  a=$(run v373 16000 32 2048 2 fp32 $fl 30)
  b=$(run v378b 16000 32 2048 2 fp32 $fl 30)
  echo "fill=$fl  v373: $a   v378b: $b"
  npu_fp
done

echo
echo '############ §2A  冷热分离（c1-like fp32 D=3 m=75 K=32 n=1024 dense, ~22 µs） ############'
printf 'round\tarm\treps\tmin\tmed\n'
for r in 1 2 3 4 5 6 7 8 9 10; do
  for arm in v373 v378b; do
    for rs in 1 30; do
      o=$(run $arm 75 32 1024 3 fp32 1.0 $rs)
      printf "%s\t%s\treps=%s\t%s\n" "$r" "$arm" "$rs" "$o"
    done
  done
done
echo '--- raw A/B (reps=1 冷) ---'
echo '--- raw A/B (reps=30 热) ---'
npu_release
echo "=== h9c done $(date -u +%H:%M:%S) ==="
