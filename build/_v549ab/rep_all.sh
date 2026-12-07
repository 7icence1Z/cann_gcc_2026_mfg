#!/bin/bash
# rep_all.sh —— 依次跑多个夹具的重复性实验（**串行**，避免抢 Device）
#   usage: rep_all.sh <priv> <N> <fx1> [fx2 ...]
# 输出：$R/repall_<priv>.out，每行  `fx i rc=.. md5=.. t_us=.. RUN ...`
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
pn=$1; N=$2; shift 2
I2=$R/pinstall/$pn/vendors/custom
MD5=$(cat $R/pinstall/$pn/kernel_md5.txt)
echo "== rep_all: kernel md5 = $MD5  priv=$pn  N=$N  fixtures=$*"
export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
export ASCEND_CUSTOM_OPP_PATH=$I2
for fx in "$@"; do
  D=$R/rep_${fx}_${pn}
  mkdir -p $D; rm -f $D/*.bin $D/*.log
  for i in $(seq 1 $N); do
    OUTBIN=$D/$i.bin timeout 300 $R/driver3 $R/fx_$fx 1 > $D/$i.log 2>&1
    rc=$?
    m=$(md5sum $D/$i.bin 2>/dev/null | cut -c1-32)
    run=$(grep -m1 '^RUN ' $D/$i.log | sed 's/^RUN //')
    tm=$(grep -m1 '^TIMING ' $D/$i.log | sed 's/.*median=\([0-9.]*\) min=\([0-9.]*\).*/\1\/\2/')
    echo "fx=$fx i=$i rc=$rc md5=$m t=$tm $run"
  done
  echo "== $fx md5 分布 =="
  md5sum $D/*.bin 2>/dev/null | cut -c1-32 | sort | uniq -c | sort -rn
  echo "== $fx verify 汇总 =="
  for f in $D/*.log; do grep -m1 '^RUN ' $f; done | sed 's/ mismatches=.*//' | sort | uniq -c
done
echo "== rep_all DONE =="
