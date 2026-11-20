# -*- coding: utf-8 -*-
"""Generate v346-gridfp16 (grid base v344) and v347-densefp16 (dense base v340).

Rule: the *skeleton* is lifted verbatim from the base package's existing function;
only the "point load + cast" layer and (for fp16) the y decode change.
Every surgery step asserts its anchor occurs exactly once.
"""
import io, os, hashlib, sys

ROOT = r'D:\cann_gcc_2026_mfg'
OPS = os.path.join(ROOT, 'ops', 'radius')


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read()


def wr(p, s):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def sub1(s, a, b, tag):
    n = s.count(a)
    assert n == 1, 'anchor %s hit %d' % (tag, n)
    return s.replace(a, b)


def subn(s, a, b, want, tag):
    """hit exactly `want` times (用于"同一个缺陷在 fp16 副本 + 继承的 fp32 副本各一次"的批量改)"""
    n = s.count(a)
    assert n == want, 'anchor %s hit %d (want %d)' % (tag, n, want)
    return s.replace(a, b)


def blob_of(src, start_anchor, tag):
    """Return (blob, start, end) of the function beginning at start_anchor,
    ending at the first '\n    return true;\n}\n' after it."""
    assert src.count(start_anchor) == 1, 'start anchor %s hit %d' % (tag, src.count(start_anchor))
    i = src.index(start_anchor)
    tail = '\n    return true;\n}\n'
    j = src.index(tail, i) + len(tail)
    return src[i:j], i, j


def copy_pkg(base, dst, drop_notes=True):
    if os.path.isdir(dst):
        raise SystemExit('refuse: %s already exists' % dst)
    for name in ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt',
                 'op_host/radius.cpp', 'op_kernel/CMakeLists.txt',
                 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
                 'op_kernel/tiling_key_radius.h']:
        s = rd(os.path.join(OPS, base, name))
        wr(os.path.join(dst, name), s)
    if not drop_notes:
        wr(os.path.join(dst, 'NOTES.md'), rd(os.path.join(OPS, base, 'NOTES.md')))


# =====================================================================
# v347-densefp16  <=  v340-gridgm   (g5 的块内稠密向量扫, fp32 -> +fp16)
# =====================================================================
def mk347():
    base = 'v340-gridgm'
    dst = os.path.join(OPS, 'v347-densefp16')
    # ⚠️ 2026-11-20 05:00：**本函数已不可重放**。基底 `v340-gridgm` 已被 g5 就地修成
    #    md5 556E254F6AB8A4EECC6F46A460DCD1FB（int32 索引表），而下面所有锚点都是按**修复前**的
    #    B5AAF42F07000CB918CFB23A5BD4D158 写的 ⇒ 重跑会在 `ub-oIXS` 处断言失败（好在它失败时
    #    不写文件，不会覆盖交付件）。交付件以 `ops/radius/v347-densefp16/op_kernel/radius.cpp`
    #    现有 md5 6E676D13870C588BC1A0FDAFAA48C172 / 109544 B 为准。
    cur_md5 = hashlib.md5(io.open(os.path.join(OPS, base, 'op_kernel/radius.cpp'), 'rb').read()
                          ).hexdigest().upper()
    assert cur_md5 == 'B5AAF42F07000CB918CFB23A5BD4D158', (
        '基底 %s 已漂移（现 md5 %s）；别再跑 mk347，交付件见模块文档字符串' % (base, cur_md5))
    copy_pkg(base, dst)
    kp = os.path.join(dst, 'op_kernel/radius.cpp')
    src = rd(kp)

    anchor = ('template <int DD>\n'
              '__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n'
              '                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n')
    blob, i0, i1 = blob_of(src, anchor, 'dense')

    # --- 1. rename ---
    blob = sub1(blob, '__aicore__ inline bool RadiusGridScan(', '__aicore__ inline bool RadiusDenseScanHalf(', 'rename')

    # --- 2. NB: 半精度多一张 half 平面 (NB*DD*2) ⇒ 按 80% UB 重解 ---
    blob = sub1(blob,
                '    const int64_t NB  = (int64_t)GrdChunk<DD>::NB;',
                '    const int64_t NB  = (int64_t)GrdChunkH<DD>::NB;',
                'NB')

    # --- 3. UB 布局: 在 oRAW 之前插一层 half 平面 ---
    blob = sub1(blob,
                '    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * DD * 4)) + 63u) & ~63u);',
                '    const uint32_t oRAWH = cur; cur = ((cur + (uint32_t)(NB * DD * 2) + 63u) & ~63u);\n'
                '    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NB * DD * 4) + 63u) & ~63u);',
                'oRAW')

    # --- 4. 张量声明: rawH 常驻, raw 常驻 (两路都留 fp32 平面) ---
    blob = sub1(blob,
                '#if !NRC_GM_PLANE\n'
                '    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));\n'
                '#endif',
                '    LocalTensor<half>     rawH(TPosition::VECCALC, oRAWH, (uint32_t)(NB * DD));\n'
                '    LocalTensor<float>    raw (TPosition::VECCALC, oRAW,  (uint32_t)(NB * DD));',
                'rawdecl')

    # --- 5. GM 指针: float -> half ---
    blob = sub1(blob,
                '    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);\n'
                '    GlobalTensor<float> gx;\n'
                '    gx.SetGlobalBuffer(xgp);',
                '    __gm__ half *xgph = reinterpret_cast<__gm__ half *>(a.x);\n'
                '    GlobalTensor<half> gxh;\n'
                '    gxh.SetGlobalBuffer(xgph);',
                'gmptr')

    # --- 6. y 行解码: 与 RadiusVecGateScanHalf 同一函数 RadiusHalf2Float ---
    blob = sub1(blob,
                '            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;\n'
                '            qy0.SetValue((uint32_t)q, yf[0]);\n'
                '            qy1.SetValue((uint32_t)q, yf[1]);\n'
                '            if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }',
                '            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qbase + q) * DD;\n'
                '            qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));\n'
                '            qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));\n'
                '            if (DD == 3) { qy2.SetValue((uint32_t)q, RadiusHalf2Float(yh[2])); }',
                'ydecode')

    # --- 7. 载入层: 交织整块 half DataCopy -> 每块一次 Cast -> 之后的 Gather 与 fp32 版逐位相同 ---
    a = blob.index('            // ---- 平面载入 ----')
    b = blob.index('            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----')
    newload = (
        '            // ---- 平面载入（fp16 版）：half 整块搬 32 B 粒度 ⇒ 一次 Cast 成 fp32 交织平面 ----\n'
        '            //   nf8 的 32 B 粒度在 half 上是 16 个元素（不是 fp32 的 8 个）：((valid*DD)+15)&~15。\n'
        '            //   Cast 覆盖整块 NB*DD（64 的倍数）：块尾未载入的通道被下面的 Duplicate(FAR) 覆盖住，\n'
        '            //   Gather 只写 [0,nvu) ⇒ 多余通道仍是 FAR ⇒ 永不命中。\n'
        '            const uint32_t nf16 = (uint32_t)(((valid * DD) + 15) & ~((int64_t)15));\n'
        '            DataCopy(rawH, gxh[(uint32_t)(nbase * DD)], nf16);\n'
        '            SetFlag<HardEvent::MTE2_V>(0);\n'
        '            WaitFlag<HardEvent::MTE2_V>(0);\n'
        '            Cast(raw, rawH, RoundMode::CAST_NONE, (uint32_t)(NB * DD));\n'
        '            PipeBarrier<PIPE_V>();\n'
        '            Duplicate(c0, GRID_FAR, (uint32_t)NB);\n'
        '            Duplicate(c1, GRID_FAR, (uint32_t)NB);\n'
        '            if (DD == 3) { Duplicate(c2, GRID_FAR, (uint32_t)NB); }\n'
        '            PipeBarrier<PIPE_V>();\n'
        '            Gather(c0, raw, ix, 0u, nvu);\n'
        '            Gather(c1, raw, ix, 4u, nvu);\n'
        '            if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }\n'
        '            PipeBarrier<PIPE_V>();\n\n')
    blob = blob[:a] + newload + blob[b:]

    # --- 8. 前置注释 + GrdChunkH + 门限常量 ---
    pre = ('// ======== [v347] fp16 臂：块内稠密向量扫（CompareScalar + GatherMask），自 v340 原样搬入 ========\n'
           '// 唯一变量 = **只有点坐标的 dtype**：\n'
           '//   v340（fp32）：DataCopy 交织整块（nf8 = 8 个 float = 32 B）→ DD 次 Gather 拆平面。\n'
           '//   v347（fp16）：DataCopy 交织整块（nf16 = 16 个 half = 32 B）→ **每块一次** Cast(CAST_NONE)\n'
           '//                  进同一个 fp32 交织平面 → 之后的 Gather / Adds / Mul / Add / CompareScalar /\n'
           '//                  GatherMask / 落写下标换算 **一个字没改**。\n'
           '//   为什么这样一定与 RadiusVecGateScanHalf 逐位相同：两边的点坐标都来自\n'
           '//     Cast(half→fp32, CAST_NONE)（fp16→fp32 无舍入），y 行都走 RadiusHalf2Float，\n'
           '//     距离都按 ((x0-y0)^2 + (x1-y1)^2) [+ (x2-y2)^2] 的同一累加次序算。\n'
           '// 块宽：fp16 多一张 NB*DD*2 的 half 平面 ⇒ 按 80% UB 预算重解（4096/2944），\n'
           '//   伪 UB 峰值 DD=2 139968 B (71.2%) / DD=3 134336 B (68.3%)。\n'
           'template <int DD>\n'
           'struct GrdChunkH {\n'
           '    enum { NB = (DD == 3) ? 2944 : 4096 };   // UB 68.3% / 71.2%\n'
           '    enum { UNIT = DD * 4 };                  // 索引表一项 = 几个 float（fp32 平面，与 fp32 版同）\n'
           '};\n'
           'constexpr int64_t DENSEH_NB = 1024;          // 进入 fp16 稠密扫的 n 门限（见 NOTES §3 的推导）\n\n')
    src = src[:i0] + pre + blob + src[i0:]

    # --- 9. 入口门: fp16 且 !seg 且 n>=256 ⇒ 先试稠密扫，失败再退回门控半精度全扫 ---
    src = sub1(src,
               '    if (FP16 && !a.seg && a.n >= 256) {\n'
               '        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);\n'
               '        return;\n'
               '    }',
               '    if (FP16 && !a.seg && a.n >= 256) {\n'
               '        // [v347] 先试稠密向量扫（fp16 · 单批 · n >= DENSEH_NB）；它自判"不可用"就交回门控全扫。\n'
               '        //   n 门限之外的一切 fp16 输入（小 n）走的还是 v328 原路，一个字节不动。\n'
               '        if (a.n >= DENSEH_NB) {\n'
               '            if (RadiusDenseScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
               '        }\n'
               '        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);\n'
               '        return;\n'
               '    }',
               'gate347')
    # ---- [第 146 炮] dtype 合法性批量修：**两个副本各 5 处**（fp16 副本 + 继承的 v340 fp32 副本）----
    #   病根：`CreateVecIndex` 的 T 由 firstValue 推出 ⇒ 传 (uint32_t)0u 就成 T=unsigned ⇒
    #         AICore 禁 unsigned↔float 转换，且 Adds 的 SupportType<unsigned...> 静态断言直接炸。
    #   真机形态：v344 L1370 `CreateVecIndex(ix,(int32_t)s,al)` / L1373 `GatherMask(ix,ix,mk_u32,...)`
    #   原则：`Gather` 的偏移表保持 uint32_t（真机编过），另开一张 int32 表给 CreateVecIndex/GatherMask，
    #         与 v344 L1421 `idx`(uint32) / L1428 `ix`(int32) 两张表并存的写法逐字同形。
    src = subn(src,
               '    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);\n',
               '    const uint32_t oIX  = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);\n'
               '    const uint32_t oIXS = cur; cur = ((cur + (uint32_t)(NB * 4) + 63u) & ~63u);'
               '   // int32 索引表（另开一块，见 v344 L1421/L1428 两张表并存）\n', 2, 'ub-oIXS')
    src = subn(src,
               '    LocalTensor<int32_t>  sel = ix.ReinterpretCast<int32_t>();\n',
               '    LocalTensor<int32_t>  sel (TPosition::VECCALC, oTT, (uint32_t)NB);\n', 2, 'sel')
    src = subn(src,
               '    LocalTensor<int32_t>  ixs = ix.ReinterpretCast<int32_t>();'
               '            // 同一块内存的 int32 视图：CreateVecIndex/GatherMask 只吃 int32\n',
               '    LocalTensor<int32_t>  ixs (TPosition::VECCALC, oIXS, (uint32_t)NB);'
               '   // CreateVecIndex/GatherMask 的 int32 表（真机法则，v344 L1428 同形）\n', 2, 'ixs')
    src = subn(src,
               'CreateVecIndex(ix, (uint32_t)0u, 64u);',
               'CreateVecIndex(ixs, (int32_t)0, 64u);', 2, 'cvi64')
    src = subn(src,
               'CreateVecIndex(ix, (uint32_t)0u, (uint32_t)NB);',
               'CreateVecIndex(ixs, (int32_t)0, (uint32_t)NB);\n'
               '    for (uint32_t e = 0; e < (uint32_t)NB; ++e) { ix.SetValue(e, e); }', 2, 'cviNB')
    src = subn(src,
               '    for (uint32_t e = 0; e < (uint32_t)NB; ++e) {\n'
               '        ix.SetValue(e, e * (uint32_t)(DD * 4));\n'
               '    }\n',
               '    for (uint32_t e = 0; e < (uint32_t)NB; ++e) {\n'
               '        ix.SetValue(e, e * (uint32_t)(DD * 4));\n'
               '        ixs.SetValue(e, (int32_t)(e * (uint32_t)(DD * 4)));\n'
               '    }\n', 2, 'table')
    src = subn(src, 'GatherMask(sel, ix, mk32', 'GatherMask(sel, ixs, mk32', 6, 'gmask')
    wr(kp, src)
    return os.path.basename(dst), kp


# =====================================================================
# v346-gridfp16   <=  v344-seggm-grid  (v332 网格桶, fp32 -> +fp16)
# =====================================================================
def mk346():
    base = 'v344-seggm-grid'
    dst = os.path.join(OPS, 'v346-gridfp16')
    copy_pkg(base, dst)
    kp = os.path.join(dst, 'op_kernel/radius.cpp')
    src = rd(kp)

    anchor = ('template <int DD>\n'
              '__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n'
              '                                      int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n')
    blob, i0, i1 = blob_of(src, anchor, 'grid')
    assert 'GRID_NB' in blob and 'RadiusGridAdv' in blob

    blob = sub1(blob, '__aicore__ inline bool RadiusGridScan(', '__aicore__ inline bool RadiusGridScanHalf(', 'rename')

    blob = sub1(blob,
                '    const uint32_t oRaw  = cur; cur = ((cur + (uint32_t)(NB * DD * 4) + 31u) & ~31u);',
                '    const uint32_t oRawH = cur; cur = ((cur + (uint32_t)(NB * DD * 2) + 31u) & ~31u);\n'
                '    const uint32_t oRaw  = cur; cur = ((cur + (uint32_t)(NB * DD * 4) + 31u) & ~31u);',
                'oRaw')

    blob = sub1(blob,
                '    LocalTensor<float>    raw  (TPosition::VECCALC, oRaw,  (uint32_t)(NB * DD));',
                '    LocalTensor<half>     rawH (TPosition::VECCALC, oRawH, (uint32_t)(NB * DD));\n'
                '    LocalTensor<float>    raw  (TPosition::VECCALC, oRaw,  (uint32_t)(NB * DD));',
                'rawdecl')

    blob = sub1(blob,
                '    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);\n'
                '    GlobalTensor<float> gx;\n'
                '    gx.SetGlobalBuffer(xgp);',
                '    __gm__ half *xgph = reinterpret_cast<__gm__ half *>(a.x);\n'
                '    GlobalTensor<half> gxh;\n'
                '    gxh.SetGlobalBuffer(xgph);',
                'gmptr')

    blob = sub1(blob,
                '            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;\n'
                '            qy0.SetValue((uint32_t)q, yf[0]);\n'
                '            qy1.SetValue((uint32_t)q, yf[1]);\n'
                '            if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }',
                '            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qbase + q) * DD;\n'
                '            qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));\n'
                '            qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));\n'
                '            if (DD == 3) { qy2.SetValue((uint32_t)q, RadiusHalf2Float(yh[2])); }',
                'ydecode')

    blob = sub1(blob,
                '            const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));\n'
                '            DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);\n'
                '            SetFlag<HardEvent::MTE2_V>(0);\n'
                '            WaitFlag<HardEvent::MTE2_V>(0);',
                '            // fp16：32 B 粒度 = 16 个 half（fp32 是 8 个 float），不沿用 /4*4 那套\n'
                '            const uint32_t nf16 = (uint32_t)(((valid * DD) + 15) & ~((int64_t)15));\n'
                '            DataCopy(rawH, gxh[(uint32_t)(nbase * DD)], nf16);\n'
                '            SetFlag<HardEvent::MTE2_V>(0);\n'
                '            WaitFlag<HardEvent::MTE2_V>(0);\n'
                '            Cast(raw, rawH, RoundMode::CAST_NONE, (uint32_t)(NB * DD));\n'
                '            PipeBarrier<PIPE_V>();',
                'load')
    # WAR: rawH 由下一块 DataCopy 覆盖，而本轮 Cast 读它
    blob = sub1(blob,
                '            Gather(c0, raw, bidx, 0u, nvu);',
                '            Gather(c0, raw, bidx, 0u, nvu);',
                'noop')
    pre = ('// ======== [v346] 网格桶的 fp16 版（自 v344 的 RadiusGridScan 原样搬入）========\n'
           '// 唯一变量 = 点坐标的 dtype（+ y 行解码）：\n'
           '//   fp32：DataCopy 交织整块（nf8 = 8 float = 32 B）→ DD 次 Gather 拆 c0/c1/c2 → 格号/散列/归并。\n'
           '//   fp16：DataCopy 交织整块（nf16 = 16 half = 32 B）→ **每块一次** Cast(CAST_NONE) 进同一个\n'
           '//         fp32 交织平面 → 之后**一行语义都没改**（格号、散列、归并、落写、块序、早退全同）。\n'
           '//   y 行走 RadiusHalf2Float ⇒ 与 RadiusVecGateScanHalf 逐位相同，故两者输出必须逐字节相同。\n'
           '// 块宽沿用 GRID_NB=2048：fp16 多一张 NB*DD*2 的 half 平面（+8 KB / +12 KB），\n'
           '//   伪 UB 峰值 DD=2 100288 B (51.0%) / DD=3 120352 B (61.2%)，远低于 176 KB 静态闸。\n'
           'constexpr int64_t GRIDH_NB = 1024;   // 进入 fp16 网格的 n 门限（见 NOTES §3 的推导）\n\n')
    src = src[:i0] + pre + blob + src[i0:]

    src = sub1(src,
               '    if (FP16 && !a.seg && a.n >= 256) {\n'
               '        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);\n'
               '        return;\n'
               '    }',
               '    if (FP16 && !a.seg && a.n >= 256) {\n'
               '        // [v346] 先试 fp16 网格桶（单批 · n >= GRIDH_NB）；不划算/不可用就交回门控半精度全扫。\n'
               '        if (a.n >= GRIDH_NB) {\n'
               '            if (RadiusGridScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
               '        }\n'
               '        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);\n'
               '        return;\n'
               '    }',
               'gate346')

    wr(kp, src)
    return os.path.basename(dst), kp


def report(dst, kp):
    b = io.open(kp, 'rb').read()
    print('%-18s %7d B  md5 %s  lines %d  crlf %d'
          % (dst, len(b), hashlib.md5(b).hexdigest().upper(), b.count(b'\n'), b.count(b'\r\n')))


if __name__ == '__main__':
    which = sys.argv[1] if len(sys.argv) > 1 else 'both'
    if which in ('347', 'both'):
        d, k = mk347()
        report(d, k)
    if which in ('346', 'both'):
        d, k = mk346()
        report(d, k)
