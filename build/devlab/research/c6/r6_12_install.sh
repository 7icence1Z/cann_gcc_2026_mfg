#!/bin/bash
# r6_12 — 安装 radius 自定义算子包，并 dump 生成的 aclnn 头
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
P=/workspace/dsh/c6/proj
I=/workspace/dsh/c6/install
rm -rf $I
mkdir -p $I
chmod +x $P/build/custom_opp_openEuler_aarch64.run
$P/build/custom_opp_openEuler_aarch64.run --quiet --install-path=$I
echo "install rc=$?"
echo
echo "===== vendors ====="
ls $I/vendors 2>&1
echo
echo "===== aclnn headers ====="
find $I -name 'aclnn_*.h' 2>/dev/null | head
echo
echo "===== set_env ====="
find $I -name 'set_env.bash' | head
echo
echo "===== aclnn_radius.h ====="
H=$(find $I -name 'aclnn_radius.h' | head -1)
echo "header=$H"
[ -n "$H" ] && cat "$H"
echo "----- rc=0 -----"
