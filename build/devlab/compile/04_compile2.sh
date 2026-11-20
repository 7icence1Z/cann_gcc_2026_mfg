#!/bin/bash
# 04 —— 用正确的 include 根再试，直到编过最小 kernel
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
INC="-I$VER/asc -I$VER/asc/include -I$VER/asc/impl -I$VER/include"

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

for FLAGS in \
  "-x cce --cce-aicore-arch=dav-c220-vec --cce-aicore-only -O2" \
  "-x cce --cce-aicore-arch=dav-c220 --cce-aicore-only -O2" \
  "--cce-aicore-arch=dav-c220-vec --cce-aicore-only -O2 -x cce" \
  "-x cce --cce-aicore-arch=dav-c220-vec -O2" \
  ; do
  rm -f /tmp/dsh/t/k1.o
  echo "===== FLAGS: $FLAGS"
  OUT=$(bisheng $FLAGS $INC -c /tmp/dsh/t/k1.cpp -o /tmp/dsh/t/k1.o 2>&1)
  RC=$?
  echo "$OUT" | head -12
  SZ=$(stat -c %s /tmp/dsh/t/k1.o 2>/dev/null || echo none)
  echo "   >>> rc=$RC obj=$SZ"
  if [ "$SZ" != "none" ] && [ "$SZ" -gt 100 ] 2>/dev/null; then
    echo "   *** SUCCESS with: $FLAGS"
    echo "$FLAGS" > /tmp/dsh/t/ok_flags.txt
    break
  fi
done
