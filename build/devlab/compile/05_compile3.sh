#!/bin/bash
# 05 —— 暴力把所有 asc 子目录加进 -I，直到编过
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux

INC=""
for d in $(find $VER/asc $VER/include -maxdepth 4 -type d 2>/dev/null); do INC="$INC -I$d"; done
INC="$INC -I$VER/include/ascendc"
echo "include dirs: $(echo $INC | tr ' ' '\n' | grep -c '^-I')"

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

for ARCH in dav-c220-vec dav-c220; do
  rm -f /tmp/dsh/t/k1.o
  echo "===== ARCH=$ARCH"
  OUT=$(bisheng -x cce --cce-aicore-arch=$ARCH --cce-aicore-only -O2 $INC \
        -c /tmp/dsh/t/k1.cpp -o /tmp/dsh/t/k1.o 2>&1)
  RC=$?
  echo "$OUT" | head -14
  SZ=$(stat -c %s /tmp/dsh/t/k1.o 2>/dev/null || echo none)
  echo "   >>> rc=$RC obj=$SZ"
  if [ "$SZ" != "none" ] && [ "$SZ" -gt 100 ] 2>/dev/null; then
    echo "ARCH=$ARCH" > /tmp/dsh/t/ok_arch.txt
    echo "$INC" > /tmp/dsh/t/ok_inc.txt
    echo "   *** COMPILED OK (arch=$ARCH)"
    break
  fi
done
