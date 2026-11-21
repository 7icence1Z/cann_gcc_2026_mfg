#!/bin/bash
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
THIS=/usr/local/Ascend/cann-9.2.1
INC=""
for d in $(find $VER/asc $VER/include -maxdepth 4 -type d); do INC="$INC -I$d"; done
D=/tmp/dsh/c2ub
mkdir -p $D
F="-xcce --cce-aicore-only -std=c++17 -O2 -Wno-c++17-extensions"

echo "=== [A] copy_matrix_cc_to_ub DECLARATION in c_api / include ==="
grep -rn "copy_matrix_cc_to_ub" $VER/include | head -10
echo "=== [A2] guarded by which arch? (file + 3 lines of context) ==="
F1=$(grep -rl "copy_matrix_cc_to_ub" $VER/include | head -1)
echo "file: $F1"
grep -n -B4 -A6 "copy_matrix_cc_to_ub" $F1 | head -30

echo
echo "=== [B] CUBE arch compile verdict ==="
for A in dav-c220-cube dav-c220; do
  echo "--- arch=$A ---"
  for n in c00_gm_f32 c01_ub_f32 c05_l1_half c06_l1ub; do
    bisheng $F --cce-aicore-arch=$A $INC -c $D/$n.cpp -o $D/${n}_$A.o > $D/${n}_$A.log
    rc=$?
    sz=$(stat -c %s $D/${n}_$A.o 2> $D/e.log || echo 0)
    if [ "$rc" = "0" ] && [ "$sz" -gt 100 ]; then
      printf '  %-14s OK  obj=%s\n' "$n" "$sz"
    else
      printf '  %-14s FAIL %s\n' "$n" "$(grep -E 'error' $D/${n}_$A.log | head -1 | cut -c1-170)"
    fi
  done
done

echo
echo "=== [C] ASM: which arms emit a fixpipe/copy instr (vec arch) ==="
for n in c00_gm_f32 c01_ub_f32 c05_l1_half c06_l1ub; do
  bisheng $F --cce-aicore-arch=dav-c220-vec $INC -S $D/$n.cpp -o $D/$n.s > $D/${n}_s.log
  echo "--- $n : asm lines=$(wc -l < $D/$n.s) ---"
  grep -ioE "fixpipe[a-z_]*|copy_matrix[a-z_]*|dma_[a-z]*|copy_gm_to_[a-z0-9]*|copy_ubuf_to_[a-z0-9]*|copy_cbuf_to_[a-z0-9]*" $D/$n.s | sort | uniq -c | sort -rn | head -6
done
