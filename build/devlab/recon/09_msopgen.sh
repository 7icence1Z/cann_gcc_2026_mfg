#!/bin/bash
# 09 —— msopgen 建工程的原料侦察
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
CANNDIR=/usr/local/Ascend/cann-9.2.1

echo "===== 1. msopgen gen 用法 ====="
msopgen gen --help 2>&1 | head -40

echo
echo "===== 2. 官方 op IR 样例 ====="
find $CANNDIR -name '*.json' 2>/dev/null | xargs grep -l 'opFileValue\|"op":' 2>/dev/null | head -5
echo "--- msopgen 包里的模板 ---"
find $CANNDIR/python/site-packages/msopgen -maxdepth 3 -type f 2>/dev/null | head -30

echo
echo "===== 3. 模板工程骨架 ====="
find $CANNDIR -maxdepth 6 -type d -name '*template*' 2>/dev/null | head -10
ls $CANNDIR/python/site-packages/msopgen 2>/dev/null

echo
echo "===== 4. ascendc kernel 编译样例（cmake 宏）====="
find $CANNDIR -name 'ascendc*.cmake' -o -name '*npu_op*.cmake' 2>/dev/null | head
find $CANNDIR -name '*.cmake' 2>/dev/null | xargs grep -l 'cce-aicore-arch' 2>/dev/null | head -3
