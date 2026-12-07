#!/bin/bash
# us4f_ab2.sh — 安装（修正：-type f 取真正的 .run）+ 7 个读数
set +e
if [ "$1" = "kick" ]; then
  setsid nohup bash /workspace/us4/us4f_ab2.sh > /workspace/us4/logs/ab2.log 2>&1 < /dev/null &
  echo KICKED
  exit 0
fi
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
M=75; KK=32; NN=2048; DD=3; RR=2.0; DT=fp16
VB=/workspace/us4/v_ab_base
VA=/workspace/us4/v_ab_a5
RB=$VB/proj/build_out/custom_opp_openEuler_aarch64.run
RA=$VA/proj/build_out/custom_opp_openEuler_aarch64.run
ls -l $RB $RA
bash $RB --quiet --nox11 --install-path=$VB/install > $VB/logs/install.log 2>&1
echo "INST_BASE=$?"
bash $RA --quiet --nox11 --install-path=$VA/install > $VA/logs/install.log 2>&1
echo "INST_A5=$?"
ls $VB/install/vendors/customize/op_impl/ai_core/tbe/kernel 2>/dev/null
ls $VA/install/vendors/customize/op_impl/ai_core/tbe/kernel 2>/dev/null

run1() {   # V var tag
  US4_BD=19 US4_VAR=$2 US4_LC=5 US4_WU=3 \
    bash /workspace/us4/us4_case.sh inner $1 $M $KK $NN $DD $RR $DT $3 > /workspace/us4/logs/$3.log 2>&1
  echo "DONE $3"
}
bash $RB --quiet --nox11 --install-path=$VB/install > $VB/logs/install.log 2>&1
run1 $VB 2 abB_base
run1 $VB 3 abC_base
run1 $VB 4 abD_base
bash $RA --quiet --nox11 --install-path=$VA/install > $VA/logs/install.log 2>&1
run1 $VA 2 abB_a5
run1 $VA 3 abC_a5
run1 $VA 4 abD_a5
bash $RB --quiet --nox11 --install-path=$VB/install > $VB/logs/install.log 2>&1
run1 $VB 4 abD_base2
bash $RA --quiet --nox11 --install-path=$VA/install > $VA/logs/install.log 2>&1
run1 $VA 4 abD_a5b
echo AB2DONE
