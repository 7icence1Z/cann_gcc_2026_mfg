#!/bin/bash
# v2608_uab.sh <tagA> <tagB> <rounds> <reps> [dense|sparse]
# interleaved A/B over the four us4-shaped fixtures; prints one line per (round,tag,cell)
set +e
A=$1; B=$2; ROUNDS=${3:-2}; REPS=${4:-5}; SFX=${5:-dense}
R=/workspace/run_9502
AH=/usr/local/Ascend/cann-9.2.1/aarch64-linux
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
run_tag() {
  TAG=$1
  I=$R/inst/$TAG/install/vendors/customize
  export ASCEND_CUSTOM_OPP_PATH=$I
  export LD_LIBRARY_PATH=$I/op_api/lib:$AH/lib64:$LD_LIBRARY_PATH
  for c in c1 c7 c2 c8; do
    case $c in
      c1) DT=fp32; D=3; K=32; N=2048; M=75; RR=2.0; IGN=0; F=u_c1;;
      c7) DT=fp16; D=3; K=32; N=2048; M=75; RR=2.0; IGN=0; F=u_c7;;
      c2) DT=fp32; D=2; K=4; N=2048; M=40; RR=1.0; IGN=0; F=u_c2;;
      c8) DT=fp16; D=2; K=8; N=2048; M=75; RR=1.0; IGN=0; F=u_c8;;
    esac
    if [ "$SFX" = "sparse" ]; then
      F=${F}s
      case $c in c1|c7) RR=0.5;; c2|c8) RR=0.5;; esac
    fi
    OUT=$($R/bin/driver3 $M $K $N $D $RR $REPS $R/fix/$F $DT $IGN 2>&1)
    T=$(echo "$OUT" | grep -o 'TIMING.*' | tail -1)
    MM=$(echo "$OUT" | grep -o 'mismatches=[0-9]*' | tail -1)
    WS=$(echo "$OUT" | grep -o 'ws_bytes=[0-9]*' | tail -1)
    echo "R${ROUND} $TAG $c $WS $MM $T"
  done
}
for r in $(seq 1 $ROUNDS); do
  ROUND=$r
  run_tag $A
  run_tag $B
done
