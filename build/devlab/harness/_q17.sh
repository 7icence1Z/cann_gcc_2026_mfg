REP=/workspace/dsh/reports
echo '=== 两臂构建 + 符号自检 ==='
sed -n '/符号字节自检/,/§P/p' $REP/l_chain.log | head -20
echo
echo '=== 源码字节 ==='
for a in v373-ntab mirrorB mirrorC; do
  f=/workspace/dsh/variants/$a/src/op_kernel/radius.cpp
  [ -f $f ] && printf '%-12s src=%7d B  md5=%s\n' "$a" "$(stat -c%s $f)" "$(md5sum $f|cut -c1-16)"
done
echo
echo '=== 内核 .o 字节 ==='
for a in v373-ntab mirrorB mirrorC; do
  o=$(ls /workspace/dsh/variants/$a/install/vendors/customize/op_impl/ai_core/tbe/kernel/ascend910b/radius/*.o 2>/dev/null|head -1)
  [ -n "$o" ] && printf '%-12s .o=%7d B  %s\n' "$a" "$(stat -c%s $o)" "$(basename $o)"
done
