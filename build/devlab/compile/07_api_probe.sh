#!/bin/bash
# 07 —— 逐原语编译裁决（c220 / 910B3）
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
INC=""
for d in $(find $VER/asc $VER/include -maxdepth 4 -type d 2>/dev/null); do INC="$INC -I$d"; done
FLAGS="-x cce --cce-aicore-arch=dav-c220-vec --cce-aicore-only -std=c++17 -O2 -Wno-c++17-extensions"
D=/tmp/dsh/t/probe
mkdir -p $D

probe() {
  local name="$1"; local body="$2"
  cat > $D/$name.cpp <<EOF
#include "kernel_operator.h"
#include "adv_api/arithprogression/arithprogression.h"
using namespace AscendC;
extern "C" __global__ __aicore__ void p_$name(GM_ADDR x, GM_ADDR y)
{
    TPipe pipe;
    TBuf<TPosition::VECCALC> buf;
    pipe.InitBuffer(buf, 32768);
    LocalTensor<int32_t> i0 = buf.Get<int32_t>();
    LocalTensor<float>   f0 = buf.GetWithOffset<float>(1024, 8192);
    LocalTensor<half>    h0 = buf.GetWithOffset<half>(1024, 16384);
    (void)i0; (void)f0; (void)h0; (void)x; (void)y;
    $body
}
EOF
  bisheng $FLAGS $INC -c $D/$name.cpp -o $D/$name.o > $D/$name.log 2>&1
  local rc=$?
  local sz=$(stat -c %s $D/$name.o 2>/dev/null || echo 0)
  if [ "$rc" = "0" ] && [ "$sz" -gt 100 ]; then
    printf '  %-22s OK      obj=%s\n' "$name" "$sz"
  else
    printf '  %-22s FAIL    %s\n' "$name" "$(grep -E 'error' $D/$name.log | head -1 | cut -c1-150)"
  fi
}

echo "===== int32 造表族 ====="
probe muls_i32      'Muls(i0, i0, (int32_t)3, (int32_t)1024);'
probe adds_i32      'Adds(i0, i0, (int32_t)1, (int32_t)1024);'
probe dup_i32       'Duplicate(i0, (int32_t)0, (int32_t)1024);'
probe shl_i32       'ShiftLeft(i0, i0, (int32_t)1, (int32_t)1024);'
probe cvi_i32       'CreateVecIndex(i0, (int32_t)0, (uint32_t)1024);'
probe cvi_half      'CreateVecIndex(h0, (half)0, (uint32_t)1024);'

echo
echo "===== Cast 双向 ====="
probe cast_i2f      'Cast(f0, i0, RoundMode::CAST_NONE, (uint32_t)1024);'
probe cast_f2i      'Cast(i0, f0, RoundMode::CAST_NONE, (uint32_t)1024);'
probe cast_f2h      'Cast(h0, f0, RoundMode::CAST_NONE, (uint32_t)1024);'

echo
echo "===== ArithProgression（第 160 炮 RE）====="
probe arithprog_i32 'ArithProgression(i0, (int32_t)0, (int32_t)1, (uint32_t)1024);'

echo
echo "===== 我们现役依赖的原语 ====="
probe copy_pad      'DataCopyPad(f0, x, DataCopyExtParams{1,1024,0,0,0}, DataCopyPadExtParams<float,false,0,0>{});'
probe compare_sc    'CompareScalar(h0, h0, (half)1, CMPMODE::LT, (uint32_t)1024);'
probe reducemax     'WholeReduceMax(f0, f0, (int32_t)1024, (int32_t)1, (int32_t)1, (int32_t)8, ReduceOrder::ORDER_ONLY_VALUE);'
probe gathermask    'uint8_t pat[32]; GatherMask(i0, i0, pat, true, (uint32_t)1, GatherMaskParams{1,1,8,0}, (uint32_t)0);'

echo
echo "===== 工具链 ====="
for t in msopgen opc atc ascendc; do printf '  %-10s %s\n' $t "$(command -v $t || echo -)"; done
