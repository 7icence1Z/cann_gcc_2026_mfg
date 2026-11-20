#!/bin/bash
# 03 —— 摸清 AscendC 编译参数，并试着真编一个最小 kernel
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux

echo "===== 1. include 布局 ====="
ls $VER/include | head -25
echo "--- kernel_operator.h 在哪 ---"
find $VER -maxdepth 3 -name 'kernel_operator.h' 2>/dev/null | head
echo "--- ascendc 相关 include 根 ---"
ls -d $VER/include/*/ 2>/dev/null | head -20

echo
echo "===== 2. 910B3 的 arch 字符串候选 ====="
bisheng --help 2>&1 | grep -i -A2 'cce-aicore-arch' | head -20

echo
echo "===== 3. 最小 kernel 源 ====="
mkdir -p /tmp/dsh/t
cat > /tmp/dsh/t/k1.cpp <<'EOF'
#include "kernel_operator.h"
using namespace AscendC;
extern "C" __global__ __aicore__ void k1(GM_ADDR x, GM_ADDR y)
{
    TPipe pipe;
    TBuf<TPosition::VECCALC> buf;
    pipe.InitBuffer(buf, 4096);
    LocalTensor<int32_t> ix = buf.Get<int32_t>();
    CreateVecIndex(ix, (int32_t)0, (uint32_t)64);
    GlobalTensor<int32_t> g;
    g.SetGlobalBuffer((__gm__ int32_t*)y);
    DataCopy(g, ix, 64);
}
EOF
wc -c /tmp/dsh/t/k1.cpp

echo
echo "===== 4. 逐个 flag 组合试编 ====="
for ARCH in dav-c220 dav-c220-vec dav_c220; do
  for INC in "$VER/include" "$VER/asc/include" "$VER/include;$VER/asc/include"; do
    INCARG=""
    IFS=';' read -ra ARR <<< "$INC"
    for a in "${ARR[@]}"; do INCARG="$INCARG -I$a"; done
    INCARG="$INCARG -I$VER/asc/impl -I$VER/asc/include/basic_api"
    echo "--- ARCH=$ARCH INC=$INC ---"
    bisheng -x cce --cce-aicore-arch=$ARCH --cce-aicore-only -O2 $INCARG \
        -c /tmp/dsh/t/k1.cpp -o /tmp/dsh/t/k1.o 2>&1 | head -6
    echo "    rc=$? size=$(stat -c %s /tmp/dsh/t/k1.o 2>/dev/null || echo none)"
  done
done
