#!/bin/bash
# AB：ms 形（m=4096 K=64 n=16384 D=2 fp32 r=0.04）上「命中读出」的净成本
#   A = pinstall/bd592（= v574 内核 + RADIUS_RDIM 旋钮，内核 md5 578A5F72…）
#   B = pinstall/rd0  （= A 的源码，**只删**命中取值：sel.GetValue + 除 DD*4 + ign 比较，槽改写 -1）
#   每个配置 3 个独立进程 × reps=3，报每次的 TIMING median。
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py
echo "=== [1] gen fixture c4ms (m=4096 K=64 n=16384 D=2 fp32 r=0.04) ==="
python3 -B $R/gen/gen_c3.py $R/fx_c4ms 4096 64 16384 2 1 1 fp32 0.04 wrap-attrlocal-global-scan --noref
echo "=== [2] build B (rd0) ==="
bash $R/build_priv.sh rd0 bg | grep -E 'kernel md5|md5|build rc=|install rc=|BUILD DONE|error:' | head -20
echo "=== [2b] B kernel md5 file ==="
cat $R/pinstall/rd0/kernel_md5.txt
rx () {   # $1=pk $2=rdim $3=tag
  I2=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I2
  if [ "$2" != "0" ]; then export RADIUS_RDIM=$2; else unset RADIUS_RDIM; fi
  for i in 1 2 3; do
    line=$(timeout 900 $R/driver3 $R/fx_c4ms 3 2>&1 | grep -m1 '^TIMING')
    echo "  $3 proc$i $line"
  done
}
echo "=== [3] A @default(48) ==="; rx bd592 0 A48
echo "=== [4] A @40 ==="; rx bd592 40 A40
echo "=== [5] A @20 ==="; rx bd592 20 A20
echo "=== [6] B @default(48) ==="; rx rd0 0 B48
echo "=== [7] B @40 ==="; rx rd0 40 B40
echo "=== [8] B @20 ==="; rx rd0 20 B20
echo "== AB DONE =="
