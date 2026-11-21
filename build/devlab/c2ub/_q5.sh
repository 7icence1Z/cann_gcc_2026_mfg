#!/bin/bash
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
INC=""
for d in $(find $VER/asc $VER/include -maxdepth 4 -type d); do INC="$INC -I$d"; done
D=/tmp/dsh/q
F="-xcce --cce-aicore-arch=dav-c220-vec --cce-aicore-only -std=c++17 -O2"
for n in q00_ctrl_f32 q01_i8_pre q02_i8_noquant q03_i8_req8 q04_f16_deq; do
  bisheng $F $INC -S $D/$n.cpp -o $D/$n.s > $D/${n}_s.log
  echo "===== $n ====="
  grep -inE "copy_matrix_cc_to_gm|copy_matrix_cc_to_ub|fixpipe|set_quant_pre|set_fpc|quant" $D/$n.s | head -12
done
echo
echo "===== side-by-side: quant-relevant asm lines, all five arms ====="
for n in q00_ctrl_f32 q01_i8_pre q02_i8_noquant q03_i8_req8 q04_f16_deq; do
  printf '%-16s ' "$n"
  grep -icE "copy_matrix_cc_to_gm" $D/$n.s | tr -d '\n'
  printf ' gm_instr  '
  grep -icE "set_quant_pre|fpc" $D/$n.s | tr -d '\n'
  printf ' quant_pre  '
  wc -l < $D/$n.s
done
