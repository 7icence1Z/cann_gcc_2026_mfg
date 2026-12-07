#!/bin/bash
# rep.sh —— c3 间歇 WA 定性用：**同一个二进制连跑 N 次**，每次一个独立进程、各留一份 OUTBIN
#   usage: rep.sh <pk> <fx> <priv-name> [N]
# 为什么每次新进程：判题机每格也是新进程；且"核尾未排空 / UB 复用"这类竞争在进程内复核会被暖态掩盖。
# 每次 `reps=1` ⇒ OUTBIN 就是**那一次**的输出，直接可比。
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
pk=$1; fx=$2; pn=$3; N=${4:-50}
I2=$R/pinstall/$pn/vendors/custom
MD5=$(cat $R/pinstall/$pn/kernel_md5.txt)
echo "== rep: kernel md5 = $MD5  priv=$pn  fixture=$fx  N=$N"
export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
export ASCEND_CUSTOM_OPP_PATH=$I2
D=$R/rep_${fx}_${pn}
mkdir -p $D; rm -f $D/*.bin $D/*.log
for i in $(seq 1 $N); do
  OUTBIN=$D/$i.bin timeout 300 $R/driver3 $R/fx_$fx 1 > $D/$i.log 2>&1
  rc=$?
  m=$(md5sum $D/$i.bin 2>/dev/null | cut -c1-32)
  run=$(grep -m1 '^RUN ' $D/$i.log | sed 's/^RUN //')
  tm=$(grep -m1 '^TIMING ' $D/$i.log | sed 's/.*min=\([0-9.]*\).*/\1/')
  echo "$i rc=$rc md5=$m t_us=$tm $run"
done
echo "== md5 分布（次数 md5）=="
md5sum $D/*.bin 2>/dev/null | cut -c1-32 | sort | uniq -c | sort -rn
echo "== rc/verify 汇总 =="
for f in $D/*.log; do grep -m1 '^RUN ' $f; done | sed 's/mismatches=.*//' | sort | uniq -c
