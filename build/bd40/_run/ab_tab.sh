set +e
# 造表单价 A/B：p574（基线，一趟造表） vs p593d（同一趟造两遍）—— 差 = 一趟造表
# 用法: ab_tab.sh <fx> <rounds> <reps>
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
R=/workspace/dsh/wr/tabslim
AB=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
fx=$1
RND=${2:-3}
REPS=${3:-20}
run_arm() {
  arm=$1; r=$2
  I2=$R/$arm/install/vendors/custom
  export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I2
  L=$AB/tab_${fx}_${arm}_r${r}.log
  md5=$(cat $R/$arm/kernel_md5.txt 2>/dev/null)
  timeout 900 $AB/driver3 $R/fx/$fx $REPS > $L 2>&1
  echo "ARM arm=$arm fx=$fx r=$r kmd5=$md5 $(grep -m1 '^RUN ' $L | sed 's/ mismatches=.*//') $(grep -m1 '^TIMING ' $L)"
}
for r in $(seq 1 $RND); do
  if [ $((r % 2)) -eq 1 ]; then run_arm p574 $r; run_arm p593d $r; else run_arm p593d $r; run_arm p574 $r; fi
done
echo "TAB-END fx=$fx"
