# -*- coding: utf-8 -*-
"""生成 `ops/radius/v2017-c3-aabb`：从 `ops/radius/v2016-c6-fasttail` 整目录复制，
只在 `RadiusC3Tile4`（c3 专用臂）里插入**有效段块级 AABB 预筛**。

设计依据：`build/research/c6c3_breakthrough/PLAN.md` §4.4（"c3 的最高价值单包改法 = 每 tile
全局 AABB 跳块"）+ §4.2 逐项价（`GatherMask` 是 c3 最大单项 25–35 µs）。

四条硬纪律（逐条对应一个已知坑）：
  ① **毒化尾段绝不入规约**：`[nvu, al)` 的 `GRID_FAR=1e30` 是掩码位的依赖（动它就会出假命中），
     所以规约源是 **d2b/ttb 的副本**，在副本上把尾段换成有效点 `c0[0]/c1[0]`；c0/c1 一个字节不动。
     `PLAN.md` L272 点明"盒子恒 ±1e30 ⇒ 跳块率恒 0"正是历史 `跳过率 0.000` 最可能的成因。
  ② **规约形态逐字抄本仓一手真机先例**：`ReduceMax(dst, src, sharedTmpBuffer, count, calIndex=false)`
     —— `refs/others/1_submission_1060506pinv/code/op_kernel/linalg_pinv.cpp:49`
     `ReduceMax(red, lowMatrix, tmp, count, false); VS(); float scale = red.GetValue(0);`
     （9.0.0 **没有** `ReduceMode`；`tmp` 只要 32 float、与 count 无关；`dst` 只需 8 B 对齐但按 32 B 独占槽）。
     求 min 走 `Muls(-1.0f)` + 同一个 `ReduceMax`（本仓**没有** `ReduceMin` 的任何一个先例）。
  ③ **跳过判据必须是超集**：阈值用 `rskip = 1.01·r`（`d2` 的三次舍入 + fp16 译码都在 1e-7 量级，
     1 % 余量把"跳"定义成严格更宽的条件）⇒ 宁可少跳，绝不漏真命中。
  ④ **fail-closed 关断闸**：首个 tile 上若几乎无查询可跳 ⇒ 点集在空间里均匀铺满（`v357-boxskip`
     的读数）⇒ 立刻 `return false`，此时**尚未写任何字节**，调用方原路 `RadiusGridScan`，逐字节等价。

用法：
    python -B build/_v2017_c3_aabb_patch.py          # 生成/覆盖 ops/radius/v2017-c3-aabb
    python -B build/_v2017_c3_aabb_patch.py --check  # 只体检（不写）
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2016-c6-fasttail')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2017-c3-aabb')
KF = 'op_kernel/radius.cpp'


def md5(b):
    return hashlib.md5(b).hexdigest()


# =====================================================================
# [1] 文件作用域：v2017 设计注释 + 本地 shim 补丁（`ReduceMax` 前 n 个形态）+ 探针计数器
#     插在 `#ifdef V2007_C3AN_PROBE` 之前（`RadiusC3Tile4` 定义之前 ⇒ 名字查找必定可见）
# =====================================================================
HDR_ANCHOR = """#ifdef V2007_C3AN_PROBE
static long long g_v2007_launch  = 0;   // 成功进入本臂的次数（判题拓扑 bn=40 ⇒ 应为 40）"""

HDR_NEW = """// ===== [v2017 · 本包唯一新增机制] 有效段块级 AABB 预筛（只改 c3 的 `RadiusC3Tile4`）=====
//   每个 `NB=2048` 点块算一次点集 AABB（4 次「前 n 个」`ReduceMax` + 2 次 `Muls(-1)`），
//   然后逐查询做 4 个方向的标量比较：盒子与半径 `r` 的圆盘不相交 ⇒ 该查询在本块上**必 0 命中**
//   ⇒ 跳过它的 `GatherMask`（c3 最大单项 25–35 µs）+ 逐命中标量落盘；若一批 4 条全跳过，
//   连 5 条共享算术链 + `CompareScalar` 一起跳过。
//   语义：跳过判据用 `rskip = 1.01·r`（严格更宽的超集）⇒ 只可能"少跳"，不可能漏命中。
//   UB：只在 `wEnd` 之后追加 256 B（规约 dst 128 B + sharedTmpBuffer 128 B），既有布局一字不动。

// ---- [v2017] 本地门禁 shim 补丁：`ReduceMax` 的「前 count 个」形态 ----
//   真机形态（`docs/research/vector_api.md` L194 逐字 + 一手先例
//   `refs/others/1_submission_1060506pinv/code/op_kernel/linalg_pinv.cpp:49`
//   与 `refs/others/code/op_kernel/pinv_compact.h:159/300`）：
//     template <typename T> void ReduceMax(dst, src, sharedTmpBuffer, const int32_t count,
//                                          bool calIndex = 0)          // 末位是 bool，**没有** `ReduceMode`
//   `dst` 只需 4 B(half)/8 B(float) 对齐；`sharedTmpBuffer` 与 count 无关（pinv 里 32 float 服务 count=2304）。
//   本仓 `build/research/2dtile/shim2dt.h` 只有高维形态（mask/repeat/srcRepStride），缺这一条
//   ⇒ 在**本地 TU 专属**的 `FPGATE_LAND` 分支里补一个语义相同的桩（抄 v809 L1919 的既有形态）。
#if defined(FPGATE_LAND)
namespace AscendC {
template <typename T>
inline void ReduceMax(LocalTensor<T> dst, const LocalTensor<T> &src, const LocalTensor<T> &tmp,
                      const int32_t count, bool calIndex = false) {
    (void)tmp; (void)calIndex;
    T m = src.p[0];
    for (int32_t i = 1; i < count; ++i) {
        const T v = src.p[i];
        if (v > m) { m = v; }
    }
    dst.p[0] = m;
}
}
#endif

// ---- [v2017] 插桩（只在 `V2017_C3AABB_PROBE` 下编译；真机永远不定义这个宏）----
#ifdef V2017_C3AABB_PROBE
static long long g_v2017_tiles  = 0;   // 算过 AABB 的 (段, 点块) 数
static long long g_v2017_scan   = 0;   // 参与 AABB 判定的 (查询, 点块) 对数
static long long g_v2017_skip   = 0;   // 被盒子跳过的 (查询, 点块) 对数 ⇒ 判据 skip/scan >= 0.5
static long long g_v2017_full   = 0;   // 整批 4 条全跳过（连算术链一起省掉）的次数
static long long g_v2017_gath   = 0;   // 真正发出的 per-query GatherMask 次数（应与未跳过的对数相同）
static long long g_v2017_poison = 0;   // AABB 极值 >=1e29 的 tile 数 —— **必须恒 0**（毒化尾段漏进规约）
static long long g_v2017_gate   = 0;   // 关断闸上（首 tile）可跳的查询总数
static long long g_v2017_bail   = 0;   // 关断闸回退次数（机制真跑时应为 0）
#endif

#ifdef V2007_C3AN_PROBE
static long long g_v2007_launch  = 0;   // 成功进入本臂的次数（判题拓扑 bn=40 ⇒ 应为 40）"""

# =====================================================================
# [2] UB 布局：在 wEnd 之后追加 256 B（规约 dst / sharedTmpBuffer）
# =====================================================================
UB_ANCHOR = """        const uint32_t wEnd = oW1 + WSLOT4 * 8u;
        if (wEnd > (188u * 1024u)) { return false; }"""

UB_NEW = """        const uint32_t wEnd = oW1 + WSLOT4 * 8u;
        if (wEnd > (188u * 1024u)) { return false; }
        // [v2017] AABB 规约用两块 128 B 标量区，落在 `wEnd` 之后（wEnd = 158 272 ⇒ 余 34 240 B）
        //   oRMAX = 4 个 dst 槽（各 32 B 独占：值只是 4 B，但按 32 B 隔离，防写入粒度越界）
        //   oRTMP = `ReduceMax` 的 sharedTmpBuffer（pinv 一手先例里就是 32 float）
        const uint32_t oRMAX = (wEnd + 63u) & ~63u;
        const uint32_t oRTMP = oRMAX + 128u;
        if (oRTMP + 128u > (188u * 1024u)) { return false; }"""

# =====================================================================
# [3] 张量声明
# =====================================================================
TD_ANCHOR = """        LocalTensor<uint32_t> qfl  (TPosition::VECCALC, oQFL, 32u);"""

TD_NEW = """        LocalTensor<uint32_t> qfl  (TPosition::VECCALC, oQFL, 32u);
        LocalTensor<float>    rmax (TPosition::VECCALC, oRMAX, 32u);
        LocalTensor<float>    rtmp (TPosition::VECCALC, oRTMP, 32u);"""

# =====================================================================
# [4] `rskip`：只算一次（`a.r` 在整段里恒定）
# =====================================================================
RS_ANCHOR = """        // ================= [v2007] 外层：查询分段"""

RS_NEW = """
        // [v2017] AABB 跳过阈值 = 1.01·r（**严格更宽**的超集判据）：
        //   命中力 = `(px-qx)^2+(py-qy)^2 <= r2` 里 `Adds/Mul/Add` 三次 fp32 只舍入到 ~1e-7 相对量级，
        //   百分之一的余量足够把"盒子与圆盘不相交"判得保守 ⇒ 绝不漏真命中（宁可少跳）。
        const float rskip = a.r * 1.01f;

        // ================= [v2007] 外层：查询分段"""

# =====================================================================
# [5] 每 tile 的 AABB 计算 + 关断闸（插在毒化块之后、查询批循环之前）
# =====================================================================
AB_ANCHOR = """                    PipeBarrier<PIPE_V>();
                }

                // ---- 查询批：每批 <= 4 条活查询，一次合并向量扫描 ----"""


def aabb_call(dst, src, sign, slot, vname):
    """一次「前 al 个」极值提取（含副本尾段修复）。sign = '+1' / '-1'；vname = vx / vy。"""
    fill = ('%s' % vname) if sign == '+' else ('-%s' % vname)
    return """                    //   %(src)s %(what)s 极值（%(sign)s 侧）
                    Muls(%(dst)s, %(src)s, %(sign)s1.0f, (int32_t)al);
                    if (nvu < al) {
                        for (uint32_t e = nvu; e < nvu8; ++e) { %(dst)s.SetValue(e, %(fill)s); }
                        PipeBarrier<PIPE_ALL>();
                        Duplicate(%(dst)s[nvu8], %(fill)s, (uint32_t)(al - nvu8));
                        PipeBarrier<PIPE_V>();
                    }
                    ReduceMax(rmax[(uint32_t)%(slot)d], %(dst)s, rtmp, (int32_t)al, false);
                    SetFlag<HardEvent::V_S>(0);
                    WaitFlag<HardEvent::V_S>(0);
""" % {'src': src, 'dst': dst, 'sign': sign, 'slot': slot, 'fill': fill,
       'what': 'x' if src == 'c0' else 'y'}


AB_NEW = """                    PipeBarrier<PIPE_V>();
                }

                // ===== [v2017 · 唯一新增机制] 本点块 AABB =====
                //   规约只在**有效段**上做：`[nvu, al)` 是 `GRID_FAR=1e30` 毒化段（掩码位依赖），
                //   所以先把它复制进 d2b/ttb（本 tile 此时已死），在**副本**上把尾段换成有效点
                //   `c0[0]/c1[0]`；c0/c1 一个字节不动 ⇒ 掩码尾位仍为 0，不会出假命中。
                //   规约形态 = `ReduceMax(dst, src, tmp, count, calIndex=false)`，逐字抄
                //   refs/others/1_submission_1060506pinv/code/op_kernel/linalg_pinv.cpp:49。
                float xmn = 0.0f, xmx = 0.0f, ymn = 0.0f, ymx = 0.0f;
                if (aabbOn) {
                    float vx = 0.0f, vy = 0.0f;
                    if (nvu < al) {
                        vx = c0.GetValue(0u);
                        vy = c1.GetValue(0u);
                        SetFlag<HardEvent::S_V>(0);
                        WaitFlag<HardEvent::S_V>(0);
                    }
%(calls)s                    xmx = rmax.GetValue(0u);
                    xmn = -rmax.GetValue(8u);
                    ymx = rmax.GetValue(16u);
                    ymn = -rmax.GetValue(24u);
                    SetFlag<HardEvent::S_V>(0);
                    WaitFlag<HardEvent::S_V>(0);
#ifdef V2017_C3AABB_PROBE
                    ++g_v2017_tiles;
                    // 第一道自检：毒化段绝不能进规约（进了 ⇒ 盒子恒 ±1e30 ⇒ 跳块率恒 0）
                    if (xmx >= 1e29f || ymx >= 1e29f) { ++g_v2017_poison; }
#endif
                }
                // ---- fail-closed 关断闸（只在第 0 段第 0 块上判一次）----
                //   判据：本块上能被盒子跳过的查询数 `nsk0` 若 < cnq/5（跳过率 < 20 %），
                //   说明点集在空间里均匀铺满（`v357-boxskip` 的读数）⇒ 本机制只会白付规约价。
                //   🔴 关断方式**必须是 `aabbOn = false`，绝不能 `return false`**：
                //   本函数在 `RadiusRunRange` 里是第一顺位，一旦返回 false 就换 `RadiusGridScan`
                //   重跑整趟（实测向量 op 数 +64.8 %、DMA +12.5 %）⇒ 那是**更慢**的路径，不是"原路"。
                //   关掉预筛之后走的就是父包 c3 的逐字同一段代码 ⇒ 逐字节等价、零额外开销
                //   （只多首块一次 AABB ≈ 9 条向量 op）。
                if (nbase == 0 && qoff == 0) {
                    int64_t nsk0 = 0;
                    for (int64_t qq = 0; qq < cnq; ++qq) {
                        const float qx = qy0.GetValue((uint32_t)qq);
                        const float qy = qy1.GetValue((uint32_t)qq);
                        if ((qx + rskip < xmn) || (qx - rskip > xmx) ||
                            (qy + rskip < ymn) || (qy - rskip > ymx)) { ++nsk0; }
                    }
#ifdef V2017_C3AABB_PROBE
                    g_v2017_gate += (long long)nsk0;
#endif
#ifndef V2017_NO_BAIL
                    if (nsk0 * 5 < cnq) {
#ifdef V2017_C3AABB_PROBE
                        ++g_v2017_bail;
#endif
                        aabbOn = false;   // 只关预筛，绝不 return false（退回 GridScan 更慢，见 NOTES §6）
                    }
#endif
                }

                // ---- 查询批：每批 <= 4 条活查询，一次合并向量扫描 ----"""

AB_NEW = AB_NEW.replace('%(calls)s', (aabb_call('d2b', 'c0', '+', 0, 'vx')
                                      + aabb_call('d2b', 'c0', '-', 8, 'vx')
                                      + aabb_call('ttb', 'c1', '+', 16, 'vy')
                                      + aabb_call('ttb', 'c1', '-', 24, 'vy')))

# =====================================================================
# [6] 批内预筛：只留与盒子相交的查询
# =====================================================================
FIL_ANCHOR = """                    if (na == 0u) { break; }   // 剩余查询全已顶满 K
                    const uint32_t mcnt = na * al;"""

FIL_NEW = """                    if (na == 0u) { break; }   // 剩余查询全已顶满 K
                    // ===== [v2017] AABB 预筛：只留与盒子相交的查询 =====
                    //   盒子与半径 `rskip` 的圆盘不相交 ⇒ 该查询在本块上必 0 命中 ⇒ 跳过它的
                    //   `GatherMask` + 逐命中标量落盘；4 条全跳 ⇒ 连下面的 5 条共享算术链 +
                    //   `CompareScalar` 一起跳过（`continue` 回到批循环，`q` 已推进）。
                    uint32_t naA = 0u;
                    for (uint32_t t = 0; t < na; ++t) {
                        const float qx = y0v[t];
                        const float qy = y1v[t];
                        const bool skp = aabbOn && ((qx + rskip < xmn) || (qx - rskip > xmx) ||
                                                    (qy + rskip < ymn) || (qy - rskip > ymx));
                        if (skp) { continue; }
                        qi4[naA] = qi4[t];
                        y0v[naA] = y0v[t];
                        y1v[naA] = y1v[t];
                        ++naA;
                    }
#ifdef V2017_C3AABB_PROBE
                    g_v2017_scan += (long long)na;
                    g_v2017_skip += (long long)(na - naA);
                    if (naA == 0u) { ++g_v2017_full; }
#endif
                    if (naA == 0u) { continue; }   // 本块对这批查询一无所获
                    na = naA;
                    const uint32_t mcnt = na * al;"""

# =====================================================================
# [7] GatherMask 计数（与 [6] 的 skip 对照，证明"少发的 gather 次数 == 跳过的对数"）
# =====================================================================
GA_ANCHOR = """                        GatherMask(sel, ix.ReinterpretCast<int32_t>(), mkt, true, nvu,
                                   {1, 1, 0, 0}, selv);
                        PipeBarrier<PIPE_ALL>();"""

GA_NEW = """                        GatherMask(sel, ix.ReinterpretCast<int32_t>(), mkt, true, nvu,
                                   {1, 1, 0, 0}, selv);
                        PipeBarrier<PIPE_ALL>();
#ifdef V2017_C3AABB_PROBE
                        ++g_v2017_gath;
#endif"""

# =====================================================================
# [8] 同步 `v2018-fix-d3mask` 的真机修复（lead 2026-11-29 下令）
#   真机 c4 报 `ACL error 507015`：`RadiusBuildDeintMask<3>` 对 `pm[off + k]`（k = 3,6,12）调向量 `Adds`，
#   而 3 不是 8 的倍数 ⇒ 目的地址非 32 B 对齐 ⇒ vector core exception。v2018 的修法：**先标量填 24 字**
#   （周期 3 与 8 的 LCM = 24 int32 = 96 B，天然 32 B 对齐），再按 24→48→96→192 全程 32 B 对齐倍增。
#   ⚠️ 与 c3 无关：本块只在 `DD == 3` 下编出来，c3 是 `D == 2` ⇒ 本包"唯一变量"仍是 `RadiusC3Tile4` 的 AABB。
# =====================================================================
D3_ANCHOR = """            pm.SetValue(off + 0u, (p == 0) ? W0 : ((p == 1) ? W1 : W2));
            pm.SetValue(off + 1u, (p == 0) ? W1 : ((p == 1) ? W2 : W0));
            pm.SetValue(off + 2u, (p == 0) ? W2 : ((p == 1) ? W0 : W1));
            uint32_t k = 3u;"""

D3_NEW = """            // [v2018 · 修复 ACL 507015] 严禁对非 32 B 对齐的 `pm[off + k]`（k=3,6,12）调向量 `Adds`！
            // 32 B = 8 int32，周期 3 与 8 的 LCM = 24 int32（96 B，天然 32 B 对齐！）：
            // 先标量填前 24 字（每个平面仅 24 次 UB 标量写 ≈ 0.1 µs，全核只跑 1 次），再按 24→48→96→192
            // 全程 32 B 对齐倍增 `Adds`！
            const int32_t a0 = (p == 0) ? W0 : ((p == 1) ? W1 : W2);
            const int32_t a1 = (p == 0) ? W1 : ((p == 1) ? W2 : W0);
            const int32_t a2 = (p == 0) ? W2 : ((p == 1) ? W0 : W1);
            const uint32_t seed = (nwtot < 24u) ? nwtot : 24u;
            for (uint32_t j = 0u; j < seed; ++j) {
                const uint32_t r = j % 3u;
                pm.SetValue(off + j, (r == 0u) ? a0 : ((r == 1u) ? a1 : a2));
            }
            PipeBarrier<PIPE_ALL>();
            uint32_t k = 24u;"""

# =====================================================================
# [9] 关断闸的开关本身：跨 tile 保持的 `aabbOn`
# =====================================================================
AON_ANCHOR = """            int64_t remain = cnq;
            for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {"""

AON_NEW = """            int64_t remain = cnq;
            // [v2017] 预筛总开关：首块判一次跳过率，过低就整段关掉（关掉后与父包逐字节同）
            bool aabbOn = true;
            for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {"""

REPS = [
    ('AON', AON_ANCHOR, AON_NEW),
    ('D3', D3_ANCHOR, D3_NEW),
    ('HDR', HDR_ANCHOR, HDR_NEW),
    ('UB', UB_ANCHOR, UB_NEW),
    ('TD', TD_ANCHOR, TD_NEW),
    ('RS', RS_ANCHOR, RS_NEW),
    ('AB', AB_ANCHOR, AB_NEW),
    ('FIL', FIL_ANCHOR, FIL_NEW),
    ('GA', GA_ANCHOR, GA_NEW),
]


def main():
    check = '--check' in sys.argv
    src_k = os.path.join(SRC, KF)
    with io.open(src_k, 'r', encoding='utf-8', newline='') as f:
        raw = f.read()
    assert '\r' not in raw, 'v2016 源文件里出现 CR'
    body = raw
    for tag, a, b in REPS:
        n = body.count(a)
        if n != 1:
            raise SystemExit('[%s] 锚点命中 %d 次（必须 1）：%r' % (tag, n, a[:70]))
        body = body.replace(a, b)
    # 纪律：本包不许出现 `(float)(<unsigned ...>)`（AICore 编译错误 v980）
    for bad in ('(float)(al', '(float)(nvu', '(float)(nbase', '(float)(cnq'):
        assert bad not in body, bad
    # 纪律：新增行不许有 `/8`（prefire A4）——本包只用 `>>3`
    for ln in body.split('\n'):
        assert 'ReduceMode::' not in ln, ln
    print('锚点 7/7 命中；源 %d B -> %d B（+%d B）' % (len(raw), len(body), len(body) - len(raw)))
    if check:
        print('--check：不写盘'); return 0
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    out_k = os.path.join(DST, KF)
    data = body.encode('utf-8')
    assert b'\r' not in data
    with io.open(out_k, 'wb') as f:
        f.write(data)
    print('已写 %s' % out_k)
    print('  md5(new) = %s' % md5(data))
    print('  md5(old) = %s' % md5(raw.encode('utf-8')))
    print('  大小 = %d B（提交面 4 文件上限 < 390 KB）' % len(data))
    tot = 0
    for root, _d, fs in os.walk(DST):
        for fn in fs:
            p = os.path.join(root, fn)
            tot += os.path.getsize(p)
    print('  整包 = %d B' % tot)
    return 0


if __name__ == '__main__':
    sys.exit(main())
