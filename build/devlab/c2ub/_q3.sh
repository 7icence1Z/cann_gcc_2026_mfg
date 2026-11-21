#!/bin/bash
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
SDK=/usr/local/Ascend/cann-9.2.1
INC=""
for d in $(find $VER/asc $VER/include -maxdepth 4 -type d); do INC="$INC -I$d"; done
D=/tmp/dsh/q
mkdir -p $D
F="-xcce --cce-aicore-arch=dav-c220-vec --cce-aicore-only -std=c++17 -O2 -Wno=c++17-extensions"

mk() {
cat > $D/$1.cpp <<EOF
#include "kernel_operator.h"
using namespace AscendC;
extern "C" __global__ __aicore__ void q_$1(GM_ADDR x, GM_ADDR y)
{
    LocalTensor<float> l0c(TPosition::CO1, 0, 4096);
    LocalTensor<half>  h0(TPosition::VECCALC, 0, 4096);
    GlobalTensor<int8_t> gi; gi.SetGlobalBuffer((__gm__ int8_t*)y);
    GlobalTensor<half>   gh; gh.SetGlobalBuffer((__gm__ half*)y);
    GlobalTensor<int32_t> g32; g32.SetGlobalBuffer((__gm__ int32_t*)y);
    GlobalTensor<float>  gf; gf.SetGlobalBuffer((__gm__ float*)y);
    FixpipeParamsV220 fp; fp.nSize=64; fp.mSize=64; fp.srcStride=64; fp.dstStride=64; fp.ndNum=1;
    (void)h0;(void)gi;(void)gh;(void)g32;(void)gf;(void)l0c;(void)fp;(void)x;
    $2
}
EOF
  bisheng $F $INC -c $D/$1.cpp -o $D/$1.o > $D/$1.log
  local rc=$?
  local sz=$(stat -c %s $D/$1.o 2> $D/e.log || echo 0)
  if [ "$rc" = "0" ] && [ "$sz" -gt 100 ]; then
    printf '  %-18s OK    obj=%s\n' "$1" "$sz"
  else
    printf '  %-18s FAIL  %s\n' "$1" "$(grep -E 'error' $D/$1.log | head -1 | cut -c1-200)"
  fi
}

echo "=== Fixpipe f32-L0C -> int8 GM compile matrix ==="
mk q00_ctrl_f32   'fp.quantPre = QuantMode_t::NoQuant; Fixpipe<float, float, CFG_ROW_MAJOR>(gf, l0c, fp);'
mk q01_i8_pre     'fp.quantPre = QuantMode_t::QF322B8_PRE; fp.deqScalar = 0x3E800000ULL; Fixpipe<int8_t, float, CFG_ROW_MAJOR>(gi, l0c, fp);'
mk q02_i8_noquant 'Fixpipe<int8_t, float, CFG_ROW_MAJOR>(gi, l0c, fp);'
mk q03_i8_req8    'fp.quantPre = QuantMode_t::REQ8; fp.deqScalar = 0x3E800000ULL; Fixpipe<int8_t, float, CFG_ROW_MAJOR>(gi, l0c, fp);'
mk q04_f16_deq    'fp.quantPre = QuantMode_t::F322F16; Fixpipe<half, float, CFG_ROW_MAJOR>(gh, l0c, fp);'
mk q05_half_out   'Fixpipe<half, float, CFG_ROW_MAJOR>(gh, l0c, fp);'
mk q06_i8_vect    'fp.quantPre = QuantMode_t::VQF322B8_PRE; Fixpipe<int8_t, float, CFG_ROW_MAJOR>(gi, l0c, fp);'
mk q07_preflag    'SetFixpipePreQuantFlag(0x3E800000ULL);'
mk q08_setquant   'SetQuantPreImpl(0x3E800000ULL);'
echo
echo "=== QuantMode_t enum body (search all of asc/include) ==="
grep -rn "QF322B8_PRE" $SDK/asc --include=*.h --include=*.hpp | grep -i "enum\|=\|," | head -20
FH=$(grep -rl "QF322B8_PRE" $SDK/asc/include/basic_api | head -1)
echo "file=$FH"
grep -n -B12 -A20 "QF322B8_PRE" $FH | head -60
