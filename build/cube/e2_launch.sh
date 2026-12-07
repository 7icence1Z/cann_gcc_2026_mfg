#!/bin/bash
# e2 — 安装 v735 并后台启动测量矩阵。
set +e
V=/workspace/dsh/variants/v735-qcells-ncby-n
echo "########## install ##########"
bash /workspace/dsh/scripts/h64_install.sh $V
echo
echo "########## launch e2 matrix ##########"
rm -f /workspace/dsh/reports/e2.done /workspace/dsh/reports/e2.tsv /workspace/dsh/reports/e2.progress
ls /workspace/dsh/scripts/e2_run.sh || cp /workspace/dsh/scripts/__e2_run.sh /workspace/dsh/scripts/e2_run.sh 2>/dev/null
setsid nohup bash /workspace/dsh/scripts/e2_run.sh > /workspace/dsh/reports/e2.nohup 2>&1 < /dev/null &
sleep 5
echo "--- progress head ---"
head -12 /workspace/dsh/reports/e2.progress 2>/dev/null
ps -ef | grep e2_run | grep -v grep | head -2
