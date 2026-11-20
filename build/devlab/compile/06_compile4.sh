#!/bin/bash
# 06 —— 加 -std=c++17，只打印 error 行
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
INC=""
for d in $(find $VER/asc $VER/include -maxdepth 4 -type d 2>/dev/null); do INC="$INC -I$d"; done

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
    PipeBarrier<PIPE_ALL>();
    GlobalTensor<int32_t> g;
    g.SetGlobalBuffer((__gm__ int32_t*)y);
    DataCopy(g, ix, 64);
}
EOF

FLAGS="-x cce --cce-aicore-arch=dav-c220-vec --cce-aicore-only -std=c++17 -O2 -Wno-c++17-extensions"
rm -f /tmp/dsh/t/k1.o
echo "cmd: bisheng $FLAGS [354 inc] -c k1.cpp"
bisheng $FLAGS $INC -c /tmp/dsh/t/k1.cpp -o /tmp/dsh/t/k1.o > /tmp/dsh/t/k1.log 2>&1
RC=$?
SZ=$(stat -c %s /tmp/dsh/t/k1.o 2>/dev/null || echo none)
echo "rc=$RC obj=$SZ  (log $(wc -l < /tmp/dsh/t/k1.log) lines)"
echo "--- errors ---"
grep -E 'error|fatal' /tmp/dsh/t/k1.log | head -20
echo "--- last 10 lines ---"
tail -10 /tmp/dsh/t/k1.log
