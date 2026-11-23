#!/bin/bash
# 满填档阶梯（2026-11-23 改：去掉 bd592 臂 —— 旧 install 来自更早窗口的 host，不可比；
# 用**同一天同一个 proj_qq** 编出来的 g1/g2/g3/g4/h1/h1k 互比，ask 是「空槽收尾在真满填档值多少」。)
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py

echo "=== [0] fixtures ==="
cat $R/fx_full/meta.txt 2>/dev/null; cat $R/fx_half/meta.txt 2>/dev/null

bd () {
  cp $R/vsrc/$1.cpp $R/proj_qq/op_kernel/radius.cpp
  bash $R/build_priv.sh $1 bg | grep -E 'build rc=|install rc=|BUILD DONE|error:'
  echo "  inst[$1]=$(cut -c1-16 $R/pinstall/$1/kernel_md5.txt 2>/dev/null)"
}
envs () {
  local I3=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I3/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I3
  export RADIUS_RDIM=20
}
rx () {
  local p=${3:-3}
  envs $1
  for i in $(seq 1 $p); do
    export OUTBIN=$R/gf_${1}_${2}_p$i.bin
    line=$(timeout 200 $R/driver3 $R/fx_$2 10 2>&1 | grep -m1 '^TIMING')
    echo "  $1 $2 p$i $line md5=$(md5sum $OUTBIN 2>/dev/null | cut -c1-12)"
  done
}

echo "=== [1] build ==="
for pk in g1 g2 g3 g4 h1 h1k; do echo "--- $pk"; bd $pk; done

echo "=== [2] fx_full (99.98% 填) ==="
for pk in g1 g2 g3 g4 h1 h1k; do rx $pk full; done

echo "=== [3] fx_half (50.8% 填，对照) ==="
for pk in g1 h1 h1k; do rx $pk half; done

echo "=== [4] OUTBIN（h1k 与基线 g1 本来就不同，只记录指纹） ==="
md5sum $R/gf_*_full_p1.bin 2>/dev/null
echo "=== FULL LADDER2 DONE ==="