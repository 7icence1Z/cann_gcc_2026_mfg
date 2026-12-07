#!/bin/bash
# us4f_ab.sh — 910B2 A/B：v2323(基线) vs v2334-arith5（唯一变量=距离链重排）
#   每个包都用**同一套探针**（us4f_patch.py）切成 B(prep 后) / C(算术+比较后) / D(完整)，
#   同形 c1（m=75 K=32 n=2048 D=3 fp16）、固定 blockDim=19、每点 --launch-count 5 --warm-up 3。
set +e
if [ "$1" = "kick" ]; then
  setsid nohup bash /workspace/us4/us4f_ab.sh > /workspace/us4/logs/ab.log 2>&1 < /dev/null &
  echo KICKED
  exit 0
fi
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
M=75; KK=32; NN=2048; DD=3; RR=2.0; DT=fp16

build_one() {   # $1 = V, $2 = src dir
  local V=$1 S=$2
  mkdir -p $V/logs
  if [ ! -d $V/proj ]; then
    mkdir -p $V
    cp /workspace/us4/v_probe/radius.json $V/radius.json
    msopgen gen -i $V/radius.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out $V/proj -op Radius > $V/logs/gen.log 2>&1
    echo "GEN_RC=$? $V"
  fi
  cp $S/op_host/radius.cpp              $V/proj/op_host/radius.cpp
  cp $S/op_kernel/radius.cpp            $V/proj/op_kernel/radius.cpp
  cp $S/op_kernel/radius_tiling.h       $V/proj/op_kernel/radius_tiling.h
  cp $S/op_kernel/tiling_key_radius.h   $V/proj/op_kernel/tiling_key_radius.h
  echo "MD5 $V $(md5sum $V/proj/op_kernel/radius.cpp)"
  ( cd $V/proj && bash build.sh > $V/logs/build.log 2>&1 )
  echo "BUILD_RC=$? $V"
  grep -c "error:" $V/logs/build.log
  local R=$(find $V/proj -name 'custom_opp_*.run' | head -1)
  echo "RUN=$R"
  [ -n "$R" ] && bash $R --quiet --nox11 --install-path=$V/install > $V/logs/install.log 2>&1
  echo "INSTALL_RC=$?"
}

run1() {   # tag var
  US4_BD=19 US4_VAR=$2 US4_LC=5 US4_WU=3 \
    bash /workspace/us4/us4_case.sh inner $1 $M $KK $NN $DD $RR $DT $3 > /workspace/us4/logs/$3.log 2>&1
  echo "DONE $3"
}

VB=/workspace/us4/v_ab_base
VA=/workspace/us4/v_ab_a5
build_one $VB /workspace/us4/src_ab_base
build_one $VA /workspace/us4/src_ab_a5

run1 $VB 2 abB_base
run1 $VB 3 abC_base
run1 $VB 4 abD_base
run1 $VA 2 abB_a5
run1 $VA 3 abC_a5
run1 $VA 4 abD_a5
# 跨 install 漂移对照：重新装回基线再量一次 D
bash $(find $VB/proj -name 'custom_opp_*.run' | head -1) --quiet --nox11 --install-path=$VB/install > $VB/logs/install2.log 2>&1
run1 $VB 4 abD_base2
run1 $VA 4 abD_a5b
echo ABDONE
