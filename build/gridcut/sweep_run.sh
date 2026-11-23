#!/bin/bash
# m 扫描（可重复执行；夹具已存在则跳过生成）
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py
echo "START $(date +%H:%M:%S)"
for m in 950 1425 1900 2850; do
  if [ ! -f $R/fx_m$m/meta.txt ]; then
    python3 -B $R/gen/gen_full.py $R/fx_m$m $m 64 16384 2 fp16 | tail -1
  else
    echo "  fx_m$m 已存在"
  fi
done
envs () { local I3=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I3/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I3; }
rx () { envs $1; export RADIUS_RDIM=$3
  for i in $(seq 1 $4); do export OUTBIN=$R/gs_${1}_${2}_b$3_p$i.bin
    echo "  $1 $2 RDIM=$3 p$i $(timeout 240 $R/driver3 $R/fx_$2 10 2>&1 | grep -m1 '^TIMING')"
  done; }
echo "=== h1k (≈满内核) ==="
for m in 950 1425 1900 2850; do for b in 20 40; do rx h1k m$m $b 3; done; done
echo "=== g4（稳定刀对照，只跑 20 块）==="
for m in 950 1900; do rx g4 m$m 20 2; done
echo "DONE $(date +%H:%M:%S)"