V3=/workspace/dsh/variants/v373-ntab/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
VB=/workspace/dsh/variants/mirrorB/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius
echo '=== 1. 两臂 .o 与执行符号 ==='
for tag in v373:B:$VB; do :; done
for pair in "v373:$V3" "mirrorB:$VB"; do
  t=${pair%%:*}; d=${pair#*:}
  o=$(ls $d/Radius_22c53a4a*.o 2>/dev/null | head -1)
  [ -z "$o" ] && { echo "$t: no .o"; continue; }
  echo "--- $t  file=$(stat -c%s $o) B ---"
  nm --size-sort -S -n "$o" 2>/dev/null | awk '{printf "%9d  %s %s\n", strtonum("0x"$2), $3, $4}' | sort -rn | head -5
done
echo
echo '=== 2. 砝码是否真的进了二进制（数 eor 指令）==='
for pair in "v373:$V3" "mirrorB:$VB"; do
  t=${pair%%:*}; d=${pair#*:}
  o=$(ls $d/Radius_22c53a4a*.o 2>/dev/null | head -1)
  [ -z "$o" ] && continue
  n=$(/usr/local/Ascend/cann-9.2.1/bin/llvm-objdump -d --no-show-raw-insn "$o" 2>/dev/null | grep -c -w eor)
  echo "$t  eor count = $n"
done
echo
echo '=== 3. 砝码常量是否出现在 .text 里（0x9e3779b9 小端）==='
for pair in "v373:$V3" "mirrorB:$VB"; do
  t=${pair%%:*}; d=${pair#*:}
  o=$(ls $d/Radius_22c53a4a*.o 2>/dev/null | head -1)
  [ -z "$o" ] && continue
  c=$(od -An -tx1 -v "$o" | tr -d ' \n' | grep -o 'b979379e' | wc -l)
  echo "$t  0x9e3779b9 出现次数 = $c"
done
