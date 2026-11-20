R=/workspace/dsh/variants/v378b-p6tail/src/op_kernel/radius.cpp
echo '=== g0h / g0t 的定义（p6need 到底是什么） ==='
grep -nE 'g0h|g0t|g1h|g1t' $R | head -24
echo
echo '=== p6tail 段的 gate 上下文 1120-1150 ==='
sed -n '1118,1148p' $R
echo
echo '=== E1/E2 进度 ==='
ps -eo pid,etime,args | grep -E 'h9e_tax' | grep -v grep | head -2
grep -vE '^FP t=' /workspace/dsh/reports/e1e2.log 2>/dev/null | tail -22
