#!/bin/bash
set +e
R=/workspace/dsh/wr/ab
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
echo "START $(date +%H:%M:%S)"
rx () { local I3=$R/pinstall/$1/vendors/custom
  export LD_LIBRARY_PATH=$I3/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  export ASCEND_CUSTOM_OPP_PATH=$I3
  for i in 1 2 3; do export OUTBIN=$R/rl_$1_$2_p$i.bin
    echo "  $1 $2 p$i $(timeout 240 $R/driver3 $R/fx_$2 10 2>&1 | grep -m1 TIMING)"
  done
  echo "    diff $1 $2: $(python3 -B $R/diffref.py $R/rl_$1_$2_p1.bin $R/fx_$2/ref.bin 64 2>&1 | head -1)"
}
for arm in bd592 g1 g2 g3 g4 h1 h1k; do rx $arm full; done
for arm in bd592 g1 h1 h1k; do rx $arm half; done
echo "DONE $(date +%H:%M:%S)"