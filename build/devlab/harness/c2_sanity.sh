#!/bin/bash
# c2 — sanity: is driver3 plumbing right, and does the multi-batch (seg) path get taken?
set +e
V=/workspace/dsh/variants/v373-ntab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
I=$V/install/vendors/customize
S=/workspace/dsh/c2
MD5=$(cut -d' ' -f1 $V/MD5.txt)
NAME=$(basename $V)
mkdir -p $S/san && cd $S
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
source $I/bin/set_env.bash 2>/dev/null
export ASCEND_CUSTOM_OPP_PATH=$I
PY=/usr/local/python3.12.16/bin/python3

one() { # D m K n r bx by reps
  D=$1; m=$2; K=$3; n=$4; rq=$5; bx=$6; by=$7; reps=${8:-20}
  B=$S/san/d${D}_m${m}_K${K}_n${n}_bx${bx}_by${by}
  mkdir -p $B
  o=$($PY $S/oracle_c2.py $m $K $n $D $rq $bx $by $B fp32 2>&1 | tail -2)
  r=$(cat $B/r.txt)
  echo "--- D=$D m=$m K=$K n=$n r=$r bx=$bx by=$by  [$o]"
  VAR_NAME=$NAME VAR_MD5=$MD5 LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64 \
    timeout 180 $S/driver3 $m $K $n $D $r $bx $by $reps $B fp32 2>&1
  echo
}

echo "########## 1. single batch (bx=by=1) r=2.0 — must reproduce the known 34.600 us median"
one 2 20 16 2048 2.0 1 1
echo "########## 2. multi batch bx=by=4 (c2's path: seg=true) r=auto"
one 2 20 16 2048 0 4 4
echo "########## 3. multi batch bx=by=8 r=auto"
one 2 20 16 2048 0 8 8
