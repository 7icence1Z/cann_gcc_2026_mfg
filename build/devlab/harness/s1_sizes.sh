AH=/usr/local/Ascend/cann-9.2.1
V=/workspace/dsh/variants/v373-ntab
O=$(ls $V/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o | head -1)
echo "O=$O  ($(stat -c%s $O) B)"
echo
echo '=== 1. 有哪些 binutils 可用 ==='
for t in llvm-nm llvm-objdump llvm-readelf nm objdump readelf size; do
  p=$(command -v $t 2>/dev/null); [ -n "$p" ] && echo "  $t -> $p"
done
for d in $AH/bin $AH/tools/bisheng_compiler/bin $AH/ccec_compiler/bin $AH/compiler/bin; do
  ls $d 2>/dev/null | grep -E '^(llvm-nm|llvm-objdump|llvm-readelf|nm|objdump|size)$' | sed "s|^|  $d/|"
done
echo
echo '=== 2. 符号字节（按大小倒序，取前 30）==='
for t in llvm-nm nm; do
  p=$(command -v $t 2>/dev/null) || continue
  if $p --size-sort -S -n $O > /tmp/sym.txt 2>/dev/null; then
    echo "--- via $t ---"
    awk '{printf "%8d  %s %s\n", strtonum("0x"$2), $3, $4}' /tmp/sym.txt 2>/dev/null | sort -rn | head -30
    echo "--- 总计 ---"
    awk '{s+=strtonum("0x"$2)} END{printf "sum of all sizes = %d B\n", s}' /tmp/sym.txt
    break
  fi
done
echo
echo '=== 3. section 字节 ==='
if command -v llvm-readelf >/dev/null 2>&1; then llvm-readelf -S $O | awk 'NF>6{printf "%10s %10d  %s\n",$2,strtonum("0x"$6),$3}' | sort -k2 -rn | head -12
elif command -v readelf >/dev/null 2>&1; then readelf -S $O | grep -E '\] \.' | head -14
else echo 'no readelf'; fi
echo
echo '=== 4. 各变体 kernel .o 字节数（镜像总量对照）==='
for v in v373-ntab v378-p6tail v378b-p6tail v377-x0cut v376-tailfill; do
  for f in /workspace/dsh/variants/$v/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o; do
    [ -f "$f" ] && printf '%-16s %8d B  %s\n' "$v" "$(stat -c%s $f)" "$(basename $f)"
  done
done
