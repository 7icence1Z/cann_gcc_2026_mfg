#!/bin/bash
# c2ub api probe: per-candidate COMPILE verdict on dav-c220 (910B3)
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2> "/tmp/dsh/err.log"
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
INC=""
for d in $(find $VER/asc $VER/include -maxdepth 4 -type d 2> "/tmp/dsh/err.log"); do INC="$INC -I$d"; done
D=/tmp/dsh/c2ub
mkdir -p $D
ARCH=${ARCH:-dav-c220-vec}
FLAGS="-xcce --cce-aicore-arch=$ARCH --cce-aicore-only -std=c++17 -O2 -Wno-c++17-extensions"

probe() {
  local name="$1"; local body="$2"
  cat > $D/$name.cpp <<EOF
#include "kernel_operator.h"
using namespace AscendC;
extern "C" __global__ __aicore__ void p_$name(GM_ADDR x, GM_ADDR y)
{
    LocalTensor<float> l0c(TPosition::CO1, 0, 4096);
    LocalTensor<float> l1f(TPosition::A1, 0, 4096);
    LocalTensor<half>  l1h(TPosition::A1, 0, 4096);
    LocalTensor<float> ubf(TPosition::VECCALC, 0, 4096);
    LocalTensor<half>  ubh(TPosition::VECCALC, 0, 4096);
    GlobalTensor<float> gf;  gf.SetGlobalBuffer((__gm__ float*)y);
    GlobalTensor<half>  gh;  gh.SetGlobalBuffer((__gm__ half*)y);
    FixpipeParamsV220 fp; fp.nSize=64; fp.mSize=64; fp.srcStride=64; fp.dstStride=64; fp.ndNum=1;
    DataCopyParams dp; dp.blockCount=1; dp.blockLen=64; dp.srcStride=0; dp.dstStride=0;
    (void)l0c;(void)l1f;(void)l1h;(void)ubf;(void)ubh;(void)gf;(void)gh;(void)fp;(void)dp;(void)x;
    $body
}
EOF
  bisheng $FLAGS $INC -c $D/$name.cpp -o $D/$name.o > $D/$name.log 2>&1
  local rc=$?
  local sz=$(stat -c %s $D/$name.o 2> "/tmp/dsh/err.log" || echo 0)
  if [ "$rc" = "0" ] && [ "$sz" -gt 100 ]; then
    printf '  %-16s OK    obj=%s\n' "$name" "$sz"
  else
    printf '  %-16s FAIL  %s\n' "$name" "$(grep -E 'error' $D/$name.log | head -1 | cut -c1-190)"
  fi
}

echo "########## ARCH=$ARCH ##########"
echo "--- 0. positive control: known-good L0C->GM (this is what the rig runs) ---"
probe c00_gm_f32  'Fixpipe<float, float, CFG_ROW_MAJOR>(gf, l0c, fp);'
echo "--- 1. L0C -> UB, public Fixpipe, dst=float ---"
probe c01_ub_f32  'Fixpipe<float, float, CFG_ROW_MAJOR>(ubf, l0c, fp);'
echo "--- 2. L0C -> UB, dst=half ---"
probe c02_ub_half 'Fixpipe<half, float, CFG_ROW_MAJOR>(ubh, l0c, fp);'
echo "--- 3. L0C -> UB via explicit CFG_NZ ---"
probe c03_ub_nz  'Fixpipe<float, float, CFG_NZ>(ubf, l0c, fp);'
echo "--- 4. L0C -> L1 fp32 (dtype check) ---"
probe c04_l1_f32  'Fixpipe<float, float, CFG_NZ>(l1f, l0c, fp);'
echo "--- 5. L0C -> L1 half (fp32->fp16 conversion) ---"
probe c05_l1_half 'Fixpipe<half, float, CFG_NZ>(l1h, l0c, fp);'
echo "--- 6. L1 -> UB DataCopy ---"
probe c06_l1ub    'DataCopy(ubh, l1h, dp);'
echo "--- 7. raw intrinsic copy_matrix_cc_to_ub ---"
probe c07_intr_ub 'copy_matrix_cc_to_ub((__ubuf__ float*)ubf.GetPhyAddr(), (__cc__ float*)l0c.GetPhyAddr(), 0, 64, 64, 64, 64, 0, QuantMode_t::F322F16, 0, 0, false, false);'
echo "--- 8. raw intrinsic copy_matrix_cc_to_cbuf (L0C->L1) ---"
probe c08_intr_cb 'copy_matrix_cc_to_cbuf((__cbuf__ half*)l1h.GetPhyAddr(), (__cc__ float*)l0c.GetPhyAddr(), 0, 64, 64, 64, 64, 0, QuantMode_t::F322F16, 0, 0, false, false);'
echo
echo "--- hit list: any 'not support' / 'static_assert' in logs ---"
grep -l "not support\|NotSupport\|static_assert" $D/*.log 2> "/tmp/dsh/err.log"
