#!/bin/bash
# r5_00 — c5 一维分带方案的逐原语编译裁决（c220 / 910B3，CANN 9.2.1）。
# 目的：把 build/research/speed2/c5.md 里 Plan A 用到的每一个原语形态都变成「已编过」，
#       而不是「未验」。注意 GATE.md §2 的口径：编过 ≠ 不崩，所以本脚本只回答"名字/签名存在"。
# 形态选择原则：**全部是 RadiusGridScan 内层今天已经活着的 API**，只改 count / 基址 / 枚举值。
set +e
source /usr/local/Ascend/ascend-toolkit/set_env.sh 2>/dev/null
VER=/usr/local/Ascend/cann-9.2.1/aarch64-linux
INC=""
for d in $(find $VER/asc $VER/include -maxdepth 4 -type d 2>/dev/null); do INC="$INC -I$d"; done
FLAGS="-x cce --cce-aicore-arch=dav-c220-vec --cce-aicore-only -std=c++17 -O2 -Wno-c++17-extensions"
D=/tmp/dsh/t/r5
mkdir -p $D

probe() {
  local name="$1"; local body="$2"
  cat > $D/$name.cpp <<EOF
#include "kernel_operator.h"
using namespace AscendC;
extern "C" __global__ __aicore__ void p_$name(GM_ADDR x, GM_ADDR y)
{
    TPipe pipe;
    TBuf<TPosition::VECCALC> buf;
    pipe.InitBuffer(buf, 160 * 1024);
    // 与 RadiusGridScan<3,true> 同址同形的槽位（NB=2048，DD=3）
    LocalTensor<float>    c0  = buf.GetWithOffset<float>(2048, 0);        // oC0
    LocalTensor<float>    c1  = buf.GetWithOffset<float>(2048, 8192);     // oC1
    LocalTensor<float>    c2  = buf.GetWithOffset<float>(2048, 16384);    // oC2
    LocalTensor<float>    pc0 = buf.GetWithOffset<float>(2048, 24576);    // 打包槽 0
    LocalTensor<float>    pc1 = buf.GetWithOffset<float>(2048, 32768);
    LocalTensor<float>    dst = buf.GetWithOffset<float>(2048, 40960);
    LocalTensor<int32_t>  ixs = buf.GetWithOffset<int32_t>(2048, 49152);  // 恒等表
    LocalTensor<int32_t>  sel = buf.GetWithOffset<int32_t>(2048, 57344);  // GatherMask 落点
    LocalTensor<uint32_t> ix  = buf.GetWithOffset<uint32_t>(2048, 65536); // 字节偏移表
    LocalTensor<uint8_t>  mk  = buf.GetWithOffset<uint8_t>(288, 73728);   // 掩码
    LocalTensor<half>     rawH= buf.GetWithOffset<half>(6144, 81920);     // fp16 交错原始面
    LocalTensor<float>    raw = buf.GetWithOffset<float>(6144, 106496);   // fp32 交错平面
    (void)c0;(void)c1;(void)c2;(void)pc0;(void)pc1;(void)dst;
    (void)ixs;(void)sel;(void)ix;(void)mk;(void)rawH;(void)raw;(void)x;(void)y;
    $body
}
EOF
  bisheng $FLAGS $INC -c $D/$name.cpp -o $D/$name.o > $D/$name.log 2>&1
  local rc=$?
  local sz=$(stat -c %s $D/$name.o 2>/dev/null || echo 0)
  if [ "$rc" = "0" ] && [ "$sz" -gt 100 ]; then
    printf '  %-24s OK      obj=%s\n' "$name" "$sz"
  else
    printf '  %-24s FAIL    %s\n' "$name" "$(grep -E 'error' $D/$name.log | head -1 | cut -c1-160)"
  fi
}

echo "===== A. 分带扫描要用、但今天只在 2048 全长上用过 → 改 count=128/384 的子段形态 ====="
probe slot_arith   'Adds(c1, c0, -1.0f, 128); Mul(c2, c1, c1, 128); CompareScalar(mk, c2, 0.25f, CMPMODE::LE, (uint32_t)128);'
probe slot_arith3  'Adds(c1, c0, -2.0f, (uint32_t)384); Mul(c2, c1, c1, (uint32_t)384); CompareScalar(mk, c2, 0.25f, CMPMODE::LE, (uint32_t)384);'

echo
echo "===== B. GatherMask 的两种新 count（band 宽 128 / 窗口 384）====="
probe gmask128     'uint64_t s = 0; GatherMask(sel, ixs, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)128, {1,1,0,0}, s);'
probe gmask384     'uint64_t s = 0; GatherMask(sel, ixs, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)384, {1,1,0,0}, s);'
probe gmask_off    'uint64_t s = 0; LocalTensor<int32_t> sel2 = sel[128]; GatherMask(sel2, ixs, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)128, {1,1,0,0}, s);'

echo
echo "===== C. Gather + 算出来的偏移表（打包一维分带：按表取 c0/c1/c2/pidx）====="
probe gather_128   'Gather(pc0, raw, ix, 0u, (uint32_t)128); Gather(pc1, raw, ix, 4u, (uint32_t)128); Gather(dst, raw, ix, 8u, (uint32_t)128);'
probe gather_384   'Gather(pc0, raw, ix, 0u, (uint32_t)384); Gather(pc1, raw, ix, 4u, (uint32_t)384);'
probe gather_i32   'Gather(sel, ixs, ix, 0u, (uint32_t)128);'

echo
echo "===== D. 打包前后的 Duplicate / Cast 用「运行期 count」======"
probe dup_dyn      'uint32_t cnt = 128u; Duplicate(pc0, 1e30f, cnt); Duplicate(pc1, 1e30f, cnt);'
probe cast_384     'Cast(dst, rawH, RoundMode::CAST_NONE, (int)(384));'
probe cast_6144    'Cast(raw, rawH, RoundMode::CAST_NONE, (int)(6144));'

echo
echo "===== E. 仅情报：CMPMODE::EQ 与 Abs 能不能编过（Plan A 的 +6% 变体才用）====="
probe cmp_eq       'CompareScalar(mk, c0, 0.5f, CMPMODE::EQ, (uint32_t)2048);'
probe abs_f32      'Abs(dst, c0, (uint32_t)2048);'

echo
echo "===== F. 现役基线形态对照（应当全 OK）====="
probe base_gmask   'uint64_t s = 0; GatherMask(sel, ixs, mk.ReinterpretCast<uint32_t>(), true, (uint32_t)2048, {1,1,0,0}, s);'
probe base_dup     'Duplicate(c0, 1e30f, (uint32_t)2048); Duplicate(c1, 1e30f, (uint32_t)2048); Duplicate(c2, 1e30f, (uint32_t)2048);'
probe base_cast    'Cast(raw, rawH, RoundMode::CAST_NONE, (int)(6144));'
probe base_gather  'Gather(c0, raw, ix, 0u, (uint32_t)2048); Gather(c1, raw, ix, 4u, (uint32_t)2048); Gather(c2, raw, ix, 8u, (uint32_t)2048);'

echo
echo "===== G. UB 账（本方案的静态峰值，按 RadiusGridScan<3,true> 实算）= 104768 B + 4 面 x 8192 B ====="
python3 - <<'PY'
NB=2048; DD=3; QM=512; FP16=1
cur=0
def al(x): return (x+63)//64*64
LV_MK=((NB//8+32)+31)//32*32
o={}
o['MK']=cur; cur=al(cur+LV_MK)
o['C0']=cur; cur=al(cur+NB*4)
o['C1']=cur; cur=al(cur+NB*4)
o['C2']=cur; cur=al(cur+NB*4)
o['D2']=cur; cur=al(cur+NB*4)
o['TT']=cur; cur=al(cur+NB*4)
o['IX']=cur; cur=al(cur+NB*4)
o['IXB']=cur; cur=al(cur+NB*4)
o['RAW']=cur; cur=al(cur+NB*DD*4)
o['RAWH']=cur; cur=al(cur+NB*DD*2)
o['QY0']=cur; cur=al(cur+QM*4)
o['QY1']=cur; cur=al(cur+QM*4)
o['QY2']=cur; cur=al(cur+QM*4)
o['QCT']=cur; cur=al(cur+QM*4)
o['QFL']=cur; cur=al(cur+QM*4)
print("  现值 ubEnd = %d B (%.1f%% of 196608)" % (cur, 100.0*cur/196608))
for k in ['C0','C1','C2','D2','TT','IX','IXB','RAW','RAWH','QY0','QCT','QFL']:
    print("   %-5s @ %6d" % (k, o[k]))
need = cur + 4*NB*4
print("  +4 面打包槽 (pc0/pc1/pc2/pj) = %d B" % (4*NB*4))
print("  合计 = %d B (%.1f%% of 196608)  余量 = %d B" % (need, 100.0*need/196608, 196608-need))
print("  静态闸 188*1024=%d ⇒ %s" % (188*1024, "PASS" if need <= 188*1024 else "FAIL"))
print("  编译期常量 NS=16 时的 band 宽 = %d lane, 窗口(2r*NS=3.1 -> 5 带) = %d lane" % (NB//16, 5*(NB//16)))
PY
