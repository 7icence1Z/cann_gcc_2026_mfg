#!/bin/bash
# m 扫描：钉住判题 c3 的「槽数」量级（今天 fx_full 上满内核 ≈59 µs，判题 c3 = 109.175 µs @20 块）
#   ⇒ 若 c3 形状 = wA 家族，则它的 m·K 应是我们的 ~1.85 倍。扫 m 找 109 µs 的落点。
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
export RADIUS_REF=$R/gen/radius_ref.py

for m in 950 1425 1900 2850; do
  python3 -B $R/gen/gen_full.py $R/fx_m$m $m 64 16384 2 fp16 | tail -1
done

envs () {
  local I3=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I3/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I3
}
rx () {  # $1=arm $2=fx $3=blocks $4=procs
  envs $1
  export RADIUS_RDIM=$3
  for i in $(seq 1 $4); do
    export OUTBIN=$R/gs_${1}_${2}_b$3_p$i.bin
    line=$(timeout 240 $R/driver3 $R/fx_$2 10 2>&1 | grep -m1 '^TIMING')
    echo "  $1 $2 RDIM=$3 p$i $line"
  done
}

echo "=== sweep（arms=h1k≈满内核 与 g4=稳定刀）==="
for m in 950 1425 1900 2850; do
  for b in 20 40; do
    rx h1k m$m $b 3
  done
done
for m in 950 1900; do rx g4 m$m 20 2; done
echo "=== SWEEP DONE ==="