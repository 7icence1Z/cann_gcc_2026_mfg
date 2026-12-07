#!/bin/bash
# c1 五段递减链（**只删不增**）：P0=现状 / P1=进 RadiusGridScan 即 return / P2=造表后 return /
#   P3=扫描完写回前 continue / P4=Process() 第一行 return（空核）
#   c1 形状：fp32 / D=3 / K=32(<64) / 单批 / m=75（TP1 签名 m*k=2400）
#   全部 @20 块（RADIUS_RDIM=20，c1 在判题机上就是 20 块那一档），每点 3 进程 × reps=3。
#   只测时间，不对拍（--noref）。
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py
for n in 2048 4096 8192; do
  python3 -B $R/gen/gen_c3.py $R/fx_c1n$n 75 32 $n 3 1 1 fp32 0.04 wrap-attrlocal-global-scan --noref | tail -1
done
echo "=== builds ==="
for p in p1 p2 p3 p4; do
  cp $R/vsrc/$p.cpp $R/proj_qq/op_kernel/radius.cpp
  bash $R/build_priv.sh $p bg | grep -E 'build rc=|install rc=|BUILD DONE|error:' | head -6
  echo "  $p src_md5=$(md5sum $R/proj_qq/op_kernel/radius.cpp | cut -c1-12) inst_md5=$(cat $R/pinstall/$p/kernel_md5.txt 2>/dev/null | cut -c1-12)"
done
rx () {   # $1=pk $2=rdim $3=n
  I2=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I2/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I2
  export RADIUS_RDIM=$2
  for i in 1 2 3; do
    line=$(timeout 300 $R/driver3 $R/fx_c1n$3 3 2>&1 | grep -m1 '^TIMING')
    echo "  $1 n=$3 p$i $line"
  done
}
for n in 2048 4096 8192; do
  echo "=== n=$n @20块 ==="
  for pk in bd592 p1 p2 p3 p4; do rx $pk 20 $n; done
done
echo "== C1CHAIN DONE =="
