# -*- coding: utf-8 -*-
"""生成 `ops/radius/v543-segvec`：把 seg 路三区扫描（`RadiusScanQuery` 的 `v313` 分支）向量化。

唯一变量（纪律 10）= `RadiusScanQuery` 里 `if (v313)` 那一支的**扫描实现**：
    标量逐点 `RadiusDist2`（~24 ns/点）
 -> 按块 DMA 取 x 平面 + 向量算 d2 + `CompareScalar` + `GatherMask` 压实命中下标。
语义（顺序 / 停表 / `ignSame` 剔除 / 空槽尾段）逐槽不变，fp16 与 `!seg` 路一字不动。

为什么打这一支：`SetTiling` 的门 `gate322 = (bx>1||by>1) && (fp16 || k>=64 || d>=3) && n<131072`
⇒ 目标格 c2（`bx>1 && by>1`、fp32、k=16、D=2、n<131072）⇒ `gate322 = false` ⇒
`probe = !(bx<=1&&by<=1&&m*k==2400) && !gate322 = true` ⇒ **c2 走的正是 `v313` 三区**（不是 `else` 的
后缀+回绕标量环）。`_pkg` 里的 4 个 seg 单元素材（fp32/fp16 × n=512/1024，bx=by=2，D=2）同样进这一支。

只改动 3 处，每处 `old` 断言全文件唯一：
  P1 文件作用域常量（SEGV_* 偏移 + NBV）——插在 `// 一对点的平方距离` 之前（v541 教训：常量必须在文件作用域，
     塞进 `enum { NB = 2048 };` 后面会变成 struct 成员 ⇒ 编译失败）。
  P2 块循环 helper `RadiusSegRange<DD>`——插在 `RadiusScanQuery` 的模板行之前。
  P3 `if (v313) {` -> `if (v313 && vecOK) { 向量体 } else if (v313) {`；`RadiusScanQuery` 末尾加默认参数
     `bool vecSeg = true`（判题包里恒 true ⇒ 无行为变化；devlab 孪生用 diag bit10 = 1024 关掉它做 A/B）。

用法： python -X utf8 -B build\\_mk_v543.py [outdir] [base-pkg]
"""
import hashlib
import io
import os
import pathlib
import shutil
import sys

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
BASE_NAME = sys.argv[2] if len(sys.argv) > 2 else "v511-f2cast"
SRC = ROOT / "ops" / "radius" / BASE_NAME
DST = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else (ROOT / "ops" / "radius" / "v543-segvec")

NBV = 1024           # 本路的块宽（1024 点/块：UB 只需 7*4 KB，且 c2 的 n~850 一块就够）
OFF = {
    "OC0": 0,
    "OC1": 4096,
    "OC2": 8192,
    "OD2": 12288,
    "OTT": 16384,
    "OJF": 20480,
    "OSL": 24576,
    "OMK": 28672,
}

# ---------------------------------------------------------------- P1: 文件作用域常量
CONSTS = """// ================= [v543-segvec] seg 路向量扫描的 UB 布局与块宽 =================
// 只被 `RadiusSegRange` / `RadiusScanQuery` 的向量支使用；`!seg` 路与 fp16 完全不碰这些偏移。
// 容量：7 个 NBV 面 + 1 个 NBV/8 掩码 = 28672 + 256 = 28928 B（< 64 KB；比 v541-segub 的 24576 B 只多 4 KB）。
constexpr int32_t SEGV_NB = %(nbv)d;
constexpr uint32_t SEGV_OC0 = %(oc0)du;
constexpr uint32_t SEGV_OC1 = %(oc1)du;
constexpr uint32_t SEGV_OC2 = %(oc2)du;
constexpr uint32_t SEGV_OD2 = %(od2)du;
constexpr uint32_t SEGV_OTT = %(ott)du;
constexpr uint32_t SEGV_OJF = %(ojf)du;
constexpr uint32_t SEGV_OSL = %(osl)du;
constexpr uint32_t SEGV_OMK = %(omk)du;
constexpr uint32_t SEGV_MKB = (uint32_t)(SEGV_NB / 8 + 128);   // 掩码面（1 bit/元素）+ 32 B 余量

""" % dict(nbv=NBV, oc0=OFF["OC0"], oc1=OFF["OC1"], oc2=OFF["OC2"], od2=OFF["OD2"],
           ott=OFF["OTT"], ojf=OFF["OJF"], osl=OFF["OSL"], omk=OFF["OMK"])

# ---------------------------------------------------------------- P2: 块循环 helper
HELPER = """// ================= [v543-segvec] seg 三区扫描的向量块循环 =================
// 调用方已用 `vecOK` 门控（fp32 + v313 + k>0 + n>0 + 预算够），本函数不再判平台。
//   emit == false：**只数**命中数（截到 cap），不写 GM —— 区域 1「数本批命中 c」用它，
//                  cap 传 k+1 就够：`ch = min(c,k)` 只需要"到没到 k"这一个比特。
//   emit == true ：按**严格升序**把命中写进 [slot+cnt, slot+cap)，攒满 cap 即停。
// 取数形态逐字抄 `RadiusGridScan` 的平面载入（radius.cpp L1190-1197 的 `#if NRC_GM_PLANE` 支，
// v540-plane 已在真机跑过）与命中压实（L1250/L1267-1277 的 CompareScalar + GatherMask + 出参计数，
// v358/v427/v511 均 8/8 Pass），唯一差别是 src0 从 int32 字节偏移表换成**float 恒等表**：
//   float 版的三件套在 `RadiusVecGateScan`/F2 臂 L1695-1697（GatherMask 取 float 数据）与 L1779
//   （`(int64_t)` 读 float 下标）上都已经真机跑过，且不必造 int32 表（第 157 炮 int32 `Muls` = RE）。
// 尾部残块的掩码位不投毒：`maskCount = nvu` 把 [nvu, al) 的位**整段排除**（与官方同题 kernel 同形态，
//   见 L1225-1229 的定案），所以 `selv` 恒 <= nvu，`sl` 里不会出现块外下标。
template <int DD>
__aicore__ inline void RadiusSegRange(__gm__ uint8_t *xbase, int64_t lo, int64_t hi, int64_t n,
                                      int64_t qi, float y0, float y1, float y2, float r2,
                                      bool ignSame, bool emit, int64_t cap, int64_t slot,
                                      __gm__ int64_t *o0, __gm__ int64_t *o1,
                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1,
                                      int64_t &cnt,
                                      LocalTensor<float> c0, LocalTensor<float> c1,
                                      LocalTensor<float> c2, LocalTensor<float> d2,
                                      LocalTensor<float> tt, LocalTensor<float> jf,
                                      LocalTensor<float> sl, LocalTensor<uint8_t> mk) {
    if (hi <= lo || cnt >= cap) { return; }
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(xbase), (uint32_t)(n * DD));
    DataCopyPadExtParams<float> ppp;
    ppp.isPad = false; ppp.leftPadding = 0u; ppp.rightPadding = 0u; ppp.paddingValue = 0.0f;
    // 块网格对齐到**全局**的 SEGV_NB 边界（不按 lo 切）：GM 起始元素必须是 8 的倍数（32 B），
    //   否则 DataCopyPad 的 src 偏移不合规；块内落在 [lo, hi) 之外的点在取出时过滤掉。
    const int64_t nb0 = (lo / (int64_t)SEGV_NB) * (int64_t)SEGV_NB;
    for (int64_t nb = nb0; nb < hi; nb += (int64_t)SEGV_NB) {
        const int64_t valid = (((n - nb) < (int64_t)SEGV_NB) ? (n - nb) : (int64_t)SEGV_NB);
        if (valid <= 0) { break; }
        const uint32_t nvu = (uint32_t)valid;
        const uint32_t al = (uint32_t)(((valid + 63) / 64) * 64);   // CompareScalar 要 64 对齐
        DataCopyExtParams cpp;
        cpp.blockCount = (uint16_t)nvu; cpp.blockLen = 4u;
        cpp.srcStride = (uint32_t)((DD - 1) * 4); cpp.dstStride = 0u; cpp.rsv = 0u;
        DataCopyPad(c0, gx[(uint32_t)(nb * DD) + 0u], cpp, ppp);
        DataCopyPad(c1, gx[(uint32_t)(nb * DD) + 1u], cpp, ppp);
        if (DD == 3) { DataCopyPad(c2, gx[(uint32_t)(nb * DD) + 2u], cpp, ppp); }
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        // d2 的累加次序与 `RadiusDist2` 逐位相同：(a0^2 + a1^2) [+ a2^2]
        Adds(d2, c0, -y0, al);
        Mul(d2, d2, d2, al);
        Adds(tt, c1, -y1, al);
        Mul(tt, tt, tt, al);
        Add(d2, d2, tt, al);
        if (DD == 3) {
            Adds(tt, c2, -y2, al);
            Mul(tt, tt, tt, al);
            Add(d2, d2, tt, al);
        }
        CompareScalar(mk, d2, r2, CMPMODE::LE, al);
        PipeBarrier<PIPE_V>();     // CompareScalar 写掩码 -> GatherMask 读掩码
        uint64_t selv = 0;
        GatherMask(sl, jf, mk.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);
        PipeBarrier<PIPE_ALL>();   // V(GatherMask) 写完 -> 标量读 sl
        int64_t nh = (int64_t)selv;
        if (nh > (int64_t)SEGV_NB) { nh = (int64_t)SEGV_NB; }   // 防御：出参异常不许越读 UB
        for (int64_t r = 0; r < nh; ++r) {
            const int64_t g = nb + (int64_t)sl.GetValue((uint32_t)r);
            if (g < lo || g >= hi) { continue; }        // 块内落区间外 = 本区域不该要的点
            if (ignSame && g == qi) { continue; }       // 与标量同口径：取出时逐点剔除
            if (emit) { RadiusPut(o0, o1, slot + cnt, qi, g, a0, b0, a1, b1); }
            ++cnt;
            if (cnt >= cap) { return; }
        }
    }
}

"""

# ---------------------------------------------------------------- P3a: 默认参数
PARAM_OLD = """                                       bool bhead = false) {"""
PARAM_NEW = """                                       bool bhead = false, bool vecSeg = true) {
    // [v543-segvec] `vecSeg` 只作用于 `v313` 三分支的扫描实现（判题包恒 true；
    //   devlab 孪生 `_pkg543/_pkg543A` 用 diag bit10 = 1024 把它关掉，做同二进制 A/B）。"""

# ---------------------------------------------------------------- P3b: 向量支
VEC_OLD = """    const bool v313 = probe && (xbe > xb) && (n > 0);
    if (r > 0.0f || r2 > 0.0f) {
        if (v313) {"""

VEC_NEW = """    const bool v313 = probe && (xbe > xb) && (n > 0);
    if (r > 0.0f || r2 > 0.0f) {
        // ================= [v543-segvec] seg 三区扫描的向量支（fp32 专用） =================
        // 门（fail-open）：只要有一项不满足就原样退回下面的标量三区，逐字节不变。
        //   ① fp16 不碰（半精度解码 + Cast 另算一条路，本发不做）
        //   ② k>0（k==0 时标量环本来就一次都不进）③ UB 预算 < 64 KB（本路 28928 B，常量级成立）
        //   ④ r2 >= 0：`CompareScalar(CMPMODE::LE)` 与标量 `d2 <= r2` 同判据，负 r2 时两者都恒假，
        //      过门也无妨；这里只为把"输入非法"的形状留给标量路。
        const bool vecOK = vecSeg && (!FP16) && (k > 0) && (r2 >= 0.0f) &&
                           (SEGV_NB == %(nbv)d);
        if (v313 && vecOK) {
            LocalTensor<float> vc0(TPosition::VECCALC, SEGV_OC0, (uint32_t)SEGV_NB);
            LocalTensor<float> vc1(TPosition::VECCALC, SEGV_OC1, (uint32_t)SEGV_NB);
            LocalTensor<float> vc2(TPosition::VECCALC, SEGV_OC2, (uint32_t)SEGV_NB);
            LocalTensor<float> vd2(TPosition::VECCALC, SEGV_OD2, (uint32_t)SEGV_NB);
            LocalTensor<float> vtt(TPosition::VECCALC, SEGV_OTT, (uint32_t)SEGV_NB);
            LocalTensor<float> vjf(TPosition::VECCALC, SEGV_OJF, (uint32_t)SEGV_NB);
            LocalTensor<float> vsl(TPosition::VECCALC, SEGV_OSL, (uint32_t)SEGV_NB);
            LocalTensor<uint8_t> vmk(TPosition::VECCALC, SEGV_OMK, SEGV_MKB);
            // ---- 恒等下标表 jf[t] = t（块内下标，0..SEGV_NB-1）----
            //   64 宽 `Adds` 链：1 次 64 元素标量填 + (jt/64 - 1) 次向量加。
            //   不用 1024 次 `SetValue`（造表在真机上 ~8 ns/项 ⇒ 那样光造表就 8 µs，正好吃掉本发的收益）。
            const int64_t jt = (((n < (int64_t)SEGV_NB) ? n : (int64_t)SEGV_NB) + 63) & ~(int64_t)63;
            for (uint32_t t = 0u; t < 64u; ++t) { vjf.SetValue(t, (float)((int32_t)t)); }
            for (int64_t ct = 1; ct * 64 < jt; ++ct) {
                Adds(vjf[(uint32_t)(ct * 64)], vjf, (float)((int32_t)(ct * 64)), 64u);
            }
            PipeBarrier<PIPE_ALL>();
            // ---- 区域 1：数本批命中 c（只数不写，截到 k+1）----
            int64_t c = 0;
            RadiusSegRange<DD>(xbase, xb, xbe, n, i, y0, y1, y2, r2, ignSame, false, k + 1,
                               0, o0, o1, a0, b0, a1, b1, c,
                               vc0, vc1, vc2, vd2, vtt, vjf, vsl, vmk);
            const int64_t ch = (c < k) ? c : k;
            // ---- 区域 2：头 = 全数组升序 [0,n) 的前 ch 个命中 ----
            int64_t cntv = 0;
            if (ch > 0) {
                RadiusSegRange<DD>(xbase, 0, n, n, i, y0, y1, y2, r2, ignSame, true, ch,
                                   slot, o0, o1, a0, b0, a1, b1, cntv,
                                   vc0, vc1, vc2, vd2, vtt, vjf, vsl, vmk);
            }
            // ---- 区域 3：尾 = [xbe,n) 升序 ++ [0,xb) 升序，攒满 k 即停 ----
            if (cntv < k) {
                RadiusSegRange<DD>(xbase, xbe, n, n, i, y0, y1, y2, r2, ignSame, true, k,
                                   slot, o0, o1, a0, b0, a1, b1, cntv,
                                   vc0, vc1, vc2, vd2, vtt, vjf, vsl, vmk);
                if (cntv < k) {
                    RadiusSegRange<DD>(xbase, 0, xb, n, i, y0, y1, y2, r2, ignSame, true, k,
                                       slot, o0, o1, a0, b0, a1, b1, cntv,
                                       vc0, vc1, vc2, vd2, vtt, vjf, vsl, vmk);
                }
            }
            cnt = cntv;
        } else if (v313) {""" % dict(nbv=NBV)

PATCHES = [
    ("P1 常量", "// 一对点的平方距离。DD 与 FP16 都是编译期常量", CONSTS + "// 一对点的平方距离。DD 与 FP16 都是编译期常量"),
    ("P2 helper", "// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。\ntemplate <int DD, bool FP16>",
     HELPER + "// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。\ntemplate <int DD, bool FP16>"),
    ("P3a 默认参数", PARAM_OLD, PARAM_NEW),
    ("P3b 向量支", VEC_OLD, VEC_NEW),
]


def main():
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    # 只保留源码；NOTES/README 由本脚本重写
    for junk in ("NOTES.md", "README.md"):
        p = DST / junk
        if p.exists():
            p.unlink()
    kf = DST / "op_kernel" / "radius.cpp"
    txt = io.open(kf, encoding="utf-8", newline="").read()
    for name, old, new in PATCHES:
        n = txt.count(old)
        assert n == 1, "%s: old 出现 %d 次（要求恰好 1）" % (name, n)
        txt = txt.replace(old, new)
    io.open(kf, "w", encoding="utf-8", newline="").write(txt)
    md5 = hashlib.md5(txt.encode("utf-8")).hexdigest().upper()
    print("KERNEL_MD5= %s" % md5)
    print("PATCHES OK: %d" % len(PATCHES))
    print("OUT= %s" % DST)


if __name__ == "__main__":
    main()
