#!/bin/bash
# r4_02 — c4 候选原语的编译裁决（c220 / 910B3，只编译不运行）
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
INC=""
for d in $(find $VER/asc $VER/include -maxdepth 4 -type d 2>/dev/null); do INC="$INC -I$d"; done
FLAGS="-x cce --cce-aicore-arch=dav-c220-vec --cce-aicore-only -std=c++17 -O2 -Wno-c++17-extensions"
D=/tmp/dsh/r4
mkdir -p $D

probe() {
  local name="$1"; local body="$2"
  cat > $D/$name.cpp <<EOF
#include "kernel_operator.h"
using namespace AscendC;
extern "C" __global__ __aicore__ void p_$name(GM_ADDR x, GM_ADDR y)
{
    constexpr uint32_t NB = 2048u;
    TPipe pipe;
    TBuf<TPosition::VECCALC> buf;
    pipe.InitBuffer(buf, 65536);
    LocalTensor<float>    f0 = buf.GetWithOffset<float>(2048, 0);
    LocalTensor<float>    f1 = buf.GetWithOffset<float>(2048, 8192);
    LocalTensor<float>    f2 = buf.GetWithOffset<float>(2048, 16384);
    LocalTensor<float>    f3 = buf.GetWithOffset<float>(2048, 24576);
    LocalTensor<int32_t>  i0 = buf.GetWithOffset<int32_t>(2048, 32768);
    LocalTensor<int32_t>  i1 = buf.GetWithOffset<int32_t>(2048, 40960);
    LocalTensor<uint32_t> u0 = buf.GetWithOffset<uint32_t>(2048, 49152);
    LocalTensor<uint8_t>  m0 = buf.GetWithOffset<uint8_t>(512, 57344);
    LocalTensor<uint8_t>  m1 = buf.GetWithOffset<uint8_t>(512, 57600);
    LocalTensor<uint8_t>  m2 = buf.GetWithOffset<uint8_t>(512, 57856);
    (void)x; (void)y;
    $body
}
EOF
  bisheng $FLAGS $INC -c $D/$name.cpp -o $D/$name.o > $D/$name.log 2>&1
  local rc=$?
  local sz=$(stat -c %s $D/$name.o 2>/dev/null || echo 0)
  if [ "$rc" = "0" ] && [ "$sz" -gt 100 ]; then
    printf '  %-22s OK      obj=%s\n' "$name" "$sz"
  else
    printf '  %-22s FAIL    %s\n' "$name" "$(grep -E 'error' $D/$name.log | head -1 | cut -c1-160)"
  fi
}

echo "===== A. 掩码 AND 族（带内预定式） ====="
probe and_u32   'And(m2.ReinterpretCast<uint32_t>(), m0.ReinterpretCast<uint32_t>(), m1.ReinterpretCast<uint32_t>(), (int32_t)64);'
probe and_u8    'And(m2, m0, m1, (int32_t)256);'
probe cmp_ge    'CompareScalar(m0, f0, (float)0.5f, CMPMODE::GE, (uint32_t)2048);'
probe cmp_le    'CompareScalar(m1, f0, (float)0.5f, CMPMODE::LE, (uint32_t)2048);'
probe abs_f     'Abs(f1, f0, (int32_t)2048);'
probe muls_i32  'Muls(i1, i0, (int32_t)8, (int32_t)2048);'

echo
echo "===== B. GatherMask 的 src = 字节偏移表（int32，值 = e*8） ====="
probe gm_byte   'uint64_t sv=0; Duplicate(i0,(int32_t)0,(int32_t)2048); GatherMask(i1, i0, m0.ReinterpretCast<uint32_t>(), true, (uint32_t)2048, GatherMaskParams{1,1,0,0}, sv);'
probe gm_selv   'uint64_t sv=0; GatherMask(i1, i0, m2.ReinterpretCast<uint32_t>(), true, (uint32_t)2048, GatherMaskParams{1,1,0,0}, sv);'

echo
echo "===== C. Gather：dst/src 与 4 B 基址（现状形态） ====="
probe gather_0  'Gather(f0, f1, u0, 0u, (uint32_t)2048);'
probe gather_4  'Gather(f0, f1, u0, 4u, (uint32_t)2048);'

echo
echo "===== D. 窄段（count=64 的 5 算 + 比较） ====="
probe narrow    'Adds(f0,f0,-1.0f,(int32_t)64); Mul(f0,f0,f0,(int32_t)64); Adds(f1,f1,-1.0f,(int32_t)64); Mul(f1,f1,f1,(int32_t)64); Add(f0,f0,f1,(int32_t)64); PipeBarrier<PIPE_V>(); CompareScalar(m0,f0,(float)0.25f,CMPMODE::LE,(uint32_t)64);'

echo
echo "===== E. 全 CU 形态（c4 臂）单 TU 汇总编一次 ====="
cat > $D/whole.cpp <<'EOF'
#include "kernel_operator.h"
using namespace AscendC;
KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY);
extern "C" __global__ __aicore__ void p_whole(GM_ADDR x, GM_ADDR y)
{
    constexpr uint32_t NB = 2048u;
    TPipe pipe;
    TBuf<TPosition::VECCALC> b;
    pipe.InitBuffer(b, 131072);
    LocalTensor<float>    c0 = b.GetWithOffset<float>(NB, 0);
    LocalTensor<float>    c1 = b.GetWithOffset<float>(NB, 8192);
    LocalTensor<float>    d2 = b.GetWithOffset<float>(NB, 16384);
    LocalTensor<float>    tt = b.GetWithOffset<float>(NB, 24576);
    LocalTensor<float>    b0 = b.GetWithOffset<float>(NB, 32768);
    LocalTensor<float>    b1 = b.GetWithOffset<float>(NB, 40960);
    LocalTensor<int32_t>  ixs= b.GetWithOffset<int32_t>(NB, 49152);
    LocalTensor<int32_t>  ix = b.GetWithOffset<int32_t>(NB, 57344);
    LocalTensor<int32_t>  sl = b.GetWithOffset<int32_t>(NB, 65536);
    LocalTensor<int32_t>  s2 = b.GetWithOffset<int32_t>(NB, 73728);
    LocalTensor<uint32_t> ixu= b.GetWithOffset<uint32_t>(NB, 57344);
    LocalTensor<uint32_t> slu= b.GetWithOffset<uint32_t>(NB, 65536);
    LocalTensor<uint8_t>  mk = b.GetWithOffset<uint8_t>(512, 81920);
    LocalTensor<uint8_t>  ma = b.GetWithOffset<uint8_t>(512, 82432);
    LocalTensor<uint8_t>  mb = b.GetWithOffset<uint8_t>(512, 82944);
    uint64_t selv = 0;
    // ---- 带内预定（2 比较 + AND）----
    CompareScalar(ma, c1, (float)0.5f, CMPMODE::LE, NB);
    CompareScalar(mb, c1, (float)0.4f, CMPMODE::GE, NB);
    PipeBarrier<PIPE_V>();
    And(mk.ReinterpretCast<uint32_t>(), ma.ReinterpretCast<uint32_t>(), mb.ReinterpretCast<uint32_t>(), (int32_t)(NB/32));
    PipeBarrier<PIPE_V>();
    GatherMask(sl, ix, mk.ReinterpretCast<uint32_t>(), true, NB, GatherMaskParams{1,1,0,0}, selv);
    PipeBarrier<PIPE_ALL>();
    uint32_t nb = (uint32_t)(((selv + 63u) / 64u) * 64u);
    if (nb > NB) { nb = NB; }
    if (nb == 0u) { return; }
    PipeBarrier<PIPE_V>();
    Gather(b0, c0, slu, 0u, nb);
    Gather(b1, c0, slu, 4u, nb);
    PipeBarrier<PIPE_V>();
    Adds(d2, b0, -1.0f, nb); Mul(d2, d2, d2, nb);
    Adds(tt, b1, -1.0f, nb); Mul(tt, tt, tt, nb); Add(d2, d2, tt, nb);
    PipeBarrier<PIPE_V>();
    CompareScalar(mk, d2, (float)0.25f, CMPMODE::LE, nb);
    PipeBarrier<PIPE_V>();
    GatherMask(s2, ix, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)selv, GatherMaskParams{1,1,0,0}, selv);
    PipeBarrier<PIPE_ALL>();
    if (selv > 0u) { s2.SetValue((int32_t)0, s2.GetValue((int32_t)0)); }
}
EOF
bisheng $FLAGS $INC -c $D/whole.cpp -o $D/whole.o > $D/whole.log 2>&1
echo "  whole.cpp rc=$?  obj=$(stat -c %s $D/whole.o 2>/dev/null || echo 0)"
grep -E 'error' $D/whole.log | head -5
echo "----- rc=0 -----"
