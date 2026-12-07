#!/bin/bash
# c1 五段递减链 第二版：**高重数 + 取 min**（本机有兄弟代理在并发编译，分钟内噪声 > 时间本身）
#   P0=bd592(=v574内核+RADIM旋钮) / P1=进GridScan即return / P2=造表后return /
#   P3=扫描完写回前continue / P4=Process()第一行return(空核)
#   全部 @20 块（RADIUS_RDIM=20）；每点 5 进程 × reps=20 ⇒ min 是 100 个样本里最不受干扰的那个。
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py
for n in 512 1024 2048; do
  python3 -B $R/gen/gen_c3.py $R/fx_c1n$n 75 32 $n 3 1 1 fp32 0.04 wrap-attrlocal-global-scan --noref | tail -1
done
rx () {   # $1=pk $2=n $3=procs
  I2=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I2
  export RADIUS_RDIM=20
  for i in $(seq 1 $3); do
    line=$(timeout 300 $R/driver3 $R/fx_c1n$2 20 2>&1 | grep -m1 '^TIMING')
    echo "  $1 n=$2 p$i $line"
  done
}
for n in 512 1024 2048; do
  echo "=== n=$n @20块 reps=20 x5 ==="
  for pk in bd592 p1 p2 p3 p4; do rx $pk $n 5; done
done
echo "== C1CHAIN2 DONE =="
