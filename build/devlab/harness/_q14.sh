REP=/workspace/dsh/reports
echo '=== 符号字节段 ==='
sed -n '/符号字节/,/装机/p' $REP/mirror_build.log
echo
echo '=== mirrorC 构建错误 ==='
grep -nE 'error|Error|ERROR' /workspace/dsh/variants/mirrorC/logs/build.log 2>/dev/null | head -12
echo
echo '=== mirrorC 源码里 ballast 位置 ==='
grep -n 'RadiusMirrorBallastC\|MIRROR-C' /workspace/dsh/variants/mirrorC/src/op_kernel/radius.cpp | head
echo
echo '=== mirrorB 源码里注入块（前 4 行 + 后 4 行）==='
grep -n 'MIRROR-B' -A3 /workspace/dsh/variants/mirrorB/src/op_kernel/radius.cpp | head -6
grep -c 's_ = (s_ \^' /workspace/dsh/variants/mirrorB/src/op_kernel/radius.cpp
echo
echo '=== L 实验进度 ==='
ps -eo pid,etime,args | grep h9j_l_mirror | grep -v grep | head -2
grep -v '^$' $REP/l_mirror.log 2>/dev/null | tail -12
