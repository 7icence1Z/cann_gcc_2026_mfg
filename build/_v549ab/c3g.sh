#!/bin/bash
# c3 第三轮：① w1 见证 RunSegs 的 s0/s1（重建，必须带 bg）② 稠密臂 4 刀阶梯 ③ v605 的 wB 补测
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py

bd () {  # $1=pk
  cp $R/vsrc/$1.cpp $R/proj_qq/op_kernel/radius.cpp
  bash $R/build_priv.sh $1 bg | grep -E 'build rc=|install rc=|BUILD DONE|error:'
  echo "  inst[$1]=$(cut -c1-16 $R/pinstall/$1/kernel_md5.txt 2>/dev/null)"
}
envs () {  # $1=pk
  local I3=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I3/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I3
  export RADIUS_RDIM=20
}
rx () {  # $1=pk $2=fx [procs]
  local p=${3:-3}
  envs $1
  for i in $(seq 1 $p); do
    export OUTBIN=$R/g_${1}_${2}_p$i.bin
    line=$(timeout 150 $R/driver3 $R/fx_$2 10 2>&1 | grep -m1 '^TIMING')
    echo "  $1 $2 p$i $line md5=$(md5sum $OUTBIN 2>/dev/null | cut -c1-12)"
  done
}

echo "=== [A] build w1（RunSegs 见证）==="
bd w1
envs w1
export OUTBIN=$R/o_w1_wA.bin
timeout 150 $R/driver3 $R/fx_wA 1 2>&1 | grep -E '^TIMING|RUN rc' | head -2
python3 $R/dec.py $OUTBIN w1_wA

echo "=== [B] 稠密臂 4 刀 ==="
for pk in g1 g2 g3 g4; do
  echo "--- build $pk"
  bd $pk
done
for pk in g1 g2 g3 g4; do
  rx $pk wA
  rx $pk wB
done

echo "=== [C] v605 的 wB 补测 ==="
rx v605 wB 1
rx bd592 wB 1
echo "== C3G DONE =="
