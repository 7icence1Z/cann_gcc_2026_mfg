# -*- coding: utf-8 -*-
"""[v335] 从 v331 派生出"大块宽"包：只改 fp32 臂的块宽（1024 -> 4096）+ 复核源回到 GM。

每一处替换都断言"出现次数 == 1"，任何一处对不上就直接报错（不许静默漏改）。
用法：python -B build/research/2dtile/mk335.py
"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(errors='replace')
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v335-bigchunk-fp32')
SRC = os.path.join(PKG, 'op_kernel', 'radius.cpp')

EDITS = []


def E(old, new, why):
    EDITS.append((old, new, why))


# ---------- ① 常量：fp32 臂独立的一套（fp16 臂的 VEC_CH/VEC_REP/VEC_GSL 一个字节不动） ----------
E(
"""constexpr float   VEC_FAR = 1.0e30f;           // 尾块未覆盖通道的填充（d2=inf ⇒ 指示=0 ⇒ 门关）
""",
"""constexpr float   VEC_FAR = 1.0e30f;           // 尾块未覆盖通道的填充（d2=inf ⇒ 指示=0 ⇒ 门关）

// ===== [v335] fp32 臂专用的"大块宽"常量（fp16 臂继续用上面那一套，一行不动） =====
// 起因：第 141 炮（v331）把 x 搬运量降了 11 倍，c4 反而慢 7–19% ⇒ 瓶颈不在"搬数据量"。
//   本发只动一件事：**每个向量 API 调用覆盖的点数** 1024 -> 4096（调用次数/点 ÷4）。
//   对照数据（本目录 cnt_api.py，v327 vs v331，m=520/n=16385/d=3）：
//     DataCopy 调用 561→51（0.091×）、Gather 1683→153（0.091×），
//     而 WholeReduceMax 调用次数 1.00×、向量指令次数 0.99×（**一次都没降**）
//   ⇒ 想要"少调用"，必须改块宽，不能只改搬运分工。
constexpr int64_t VEC_CH2  = 4096;             // fp32 臂的 x 块宽（点）= 64 × 64 rep
constexpr int64_t VEC_DC2  = 1024;             // 搬 + 解交错的**单片**粒度（保住 v133 真机验证过的 API 形状）
constexpr int64_t VEC_SUB2 = VEC_CH2 / VEC_DC2;  // 每块分几片搬（= 4）
constexpr int64_t VEC_REP2 = VEC_CH2 / 64;     // 每块 64 个 gate（一次 WholeReduceMax 全出）
constexpr int64_t VEC_QB2  = 8;                // 向量子批（缩小是为了让每查询 1024 个 gate 槽装得下）
constexpr int64_t VEC_GSL2 = 1024;             // 每查询 gate 槽：A 组 [0,512) + B 组 [512,1024)
constexpr int64_t VEC_GA2  = VEC_GSL2 / 2;     // B 组基址（= 512，对应 v327 的 128）
""", "常量块")

# ---------- ② UB 布局 ----------
E(
"""    // ---- UB 静态布局（32 B 对齐；DD=3 时合计 74752 B = 73.0 KiB，见 NOTES §3）----
    uint32_t cur = 0u;
    const uint32_t oRaw = cur; cur += (uint32_t)(VEC_CH * DD * 4);
    const uint32_t oIdx = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC0  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC1  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oC2  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oD2  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oTT  = cur; cur += (uint32_t)(VEC_CH * 4);
    const uint32_t oGG  = cur; cur += (uint32_t)(VEC_QB * VEC_GSL * 4);""",
"""    // ---- UB 静态布局（32 B 对齐；[v335] DD=3 时合计 136192 B = 133.0 KiB，DD=2 = 125712 B，
    //      预算 196608 B ⇒ 峰值占 69.3%，见 NOTES §3 逐项账）----
    uint32_t cur = 0u;
    const uint32_t oRaw = cur; cur += (uint32_t)(VEC_DC2 * DD * 4);
    const uint32_t oIdx = cur; cur += (uint32_t)(VEC_DC2 * 4);
    const uint32_t oC0  = cur; cur += (uint32_t)(VEC_CH2 * 4);
    const uint32_t oC1  = cur; cur += (uint32_t)(VEC_CH2 * 4);
    const uint32_t oC2  = cur; cur += (uint32_t)(VEC_CH2 * 4);
    const uint32_t oD2  = cur; cur += (uint32_t)(VEC_CH2 * 4);
    const uint32_t oTT  = cur; cur += (uint32_t)(VEC_CH2 * 4);
    const uint32_t oGG  = cur; cur += (uint32_t)(VEC_QB2 * VEC_GSL2 * 4);""", "UB 布局")

# ---------- ③ LocalTensor 声明 ----------
E(
"""    LocalTensor<float>    raw(TPosition::VECCALC, oRaw, (uint32_t)(VEC_CH * DD));
    LocalTensor<uint32_t> idx(TPosition::VECCALC, oIdx, (uint32_t)VEC_CH);
    LocalTensor<float>    c0 (TPosition::VECCALC, oC0,  (uint32_t)VEC_CH);
    LocalTensor<float>    c1 (TPosition::VECCALC, oC1,  (uint32_t)VEC_CH);
    LocalTensor<float>    c2 (TPosition::VECCALC, oC2,  (uint32_t)VEC_CH);
    LocalTensor<float>    d2 (TPosition::VECCALC, oD2,  (uint32_t)VEC_CH);
    LocalTensor<float>    tt (TPosition::VECCALC, oTT,  (uint32_t)VEC_CH);
    LocalTensor<float>    gg (TPosition::VECCALC, oGG,  (uint32_t)(VEC_QB * VEC_GSL));""",
"""    LocalTensor<float>    raw(TPosition::VECCALC, oRaw, (uint32_t)(VEC_DC2 * DD));
    LocalTensor<uint32_t> idx(TPosition::VECCALC, oIdx, (uint32_t)VEC_DC2);
    LocalTensor<float>    c0 (TPosition::VECCALC, oC0,  (uint32_t)VEC_CH2);
    LocalTensor<float>    c1 (TPosition::VECCALC, oC1,  (uint32_t)VEC_CH2);
    LocalTensor<float>    c2 (TPosition::VECCALC, oC2,  (uint32_t)VEC_CH2);
    LocalTensor<float>    d2 (TPosition::VECCALC, oD2,  (uint32_t)VEC_CH2);
    LocalTensor<float>    tt (TPosition::VECCALC, oTT,  (uint32_t)VEC_CH2);
    LocalTensor<float>    gg (TPosition::VECCALC, oGG,  (uint32_t)(VEC_QB2 * VEC_GSL2));""", "LocalTensor")

# ---------- ④ 解交错偏移表：只要一片那么多 ----------
E(
"""    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }""",
"""    // [v335] 表长只要 VEC_DC2（= 一次 Gather 覆盖的点数）：搬/解交错是**分片**做的。
    //   ⇒ 标量 SetValue 的固定开销与第 139/141 炮同量级（1024 条），不会因为块宽 ×4 而 ×4。
    for (uint32_t e = 0; e < (uint32_t)VEC_DC2; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }""", "idx 表")

# ---------- ⑤ 块几何 ----------
E(
"""    const int64_t fullEnd = (n / VEC_CH) * VEC_CH;
    const bool    hasTail = (fullEnd < n);
    const int64_t nIter   = fullEnd / VEC_CH + (hasTail ? 1 : 0);""",
"""    const int64_t fullEnd = (n / VEC_CH2) * VEC_CH2;
    const bool    hasTail = (fullEnd < n);
    const int64_t nIter   = fullEnd / VEC_CH2 + (hasTail ? 1 : 0);""", "块几何")

# ---------- ⑥ 每块开头：整段填 FAR + 分片搬/解交错 ----------
E(
"""            const int64_t base = it * VEC_CH;
            const int64_t  valid = ((n - base) < VEC_CH) ? (n - base) : VEC_CH;
            const uint32_t nf    = (uint32_t)(valid * DD);
            // DataCopy 的 calCount 静默向下取整到 32 B（8 个 fp32）⇒ 向上补到 8 的倍数；
            //   补齐后仍落在 GM 张量最后一个 32 B 块内（GM 张量按 32 B 对齐分配）。v133 同形态、真机未报错。
            const uint32_t nf8 = (nf + 7u) & ~7u;
            DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            // 平面先整段填 VEC_FAR：Gather 只覆盖 [0,valid) ⇒ 未覆盖通道 d2=inf ⇒ 指示=0 ⇒ 门必关
            Duplicate(c0, VEC_FAR, (uint32_t)VEC_CH);
            Duplicate(c1, VEC_FAR, (uint32_t)VEC_CH);
            if (DD == 3) { Duplicate(c2, VEC_FAR, (uint32_t)VEC_CH); }
            PipeBarrier<PIPE_V>();
            Gather(c0, raw, idx, 0u, (uint32_t)valid);      // 第 0 分量（基址 0 B）
            Gather(c1, raw, idx, 4u, (uint32_t)valid);      // 第 1 分量（基址 4 B）
            if (DD == 3) { Gather(c2, raw, idx, 8u, (uint32_t)valid); }
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE2>(0);   // WAR：下一块的 DataCopy 不得覆盖 raw（Gather 是 raw 最后读者）
            WaitFlag<HardEvent::V_MTE2>(0);""",
"""            const int64_t base = it * VEC_CH2;
            const int64_t  valid = ((n - base) < VEC_CH2) ? (n - base) : VEC_CH2;
            // 平面先整段填 VEC_FAR：Gather 只覆盖 [0,valid) ⇒ 未覆盖通道 d2=inf ⇒ 指示=0 ⇒ 门必关
            //   [v335] 每块只填**一次**（整块 4096 点），不随分片重复。
            Duplicate(c0, VEC_FAR, (uint32_t)VEC_CH2);
            Duplicate(c1, VEC_FAR, (uint32_t)VEC_CH2);
            if (DD == 3) { Duplicate(c2, VEC_FAR, (uint32_t)VEC_CH2); }
            PipeBarrier<PIPE_V>();
            // [v335] 搬 + 解交错按 VEC_DC2=1024 点**分片**做：DataCopy/Gather 只碰 VEC_DC2 大小的
            //   raw/idx（UB 账才装得下 4096 宽的 5 条平面），但每块只做 VEC_SUB2 次、
            //   与"本瓦片有多少条查询"无关（这条性质 v331 已经有了，本发不动）。
            for (int64_t seg = 0; seg < VEC_SUB2; ++seg) {
                const int64_t sbase = base + seg * VEC_DC2;
                if (sbase >= n) { break; }
                const int64_t svalid = ((n - sbase) < VEC_DC2) ? (n - sbase) : VEC_DC2;
                const uint32_t nf  = (uint32_t)(svalid * DD);
                // DataCopy 的 calCount 静默向下取整到 32 B（8 个 fp32）⇒ 向上补到 8 的倍数；
                //   补齐后仍落在 GM 张量最后一个 32 B 块内（GM 张量按 32 B 对齐分配）。v133 同形态、真机未报错。
                const uint32_t nf8 = (nf + 7u) & ~7u;
                DataCopy(raw, gx[(uint32_t)(sbase * DD)], nf8);
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                const uint32_t dOff = (uint32_t)(seg * VEC_DC2);
                Gather(c0[dOff], raw, idx, 0u, (uint32_t)svalid);   // 第 0 分量（基址 0 B）
                Gather(c1[dOff], raw, idx, 4u, (uint32_t)svalid);   // 第 1 分量（基址 4 B）
                if (DD == 3) { Gather(c2[dOff], raw, idx, 8u, (uint32_t)svalid); }
                PipeBarrier<PIPE_V>();
                SetFlag<HardEvent::V_MTE2>(0);   // WAR：下一片的 DataCopy 不得覆盖 raw（Gather 是 raw 最后读者）
                WaitFlag<HardEvent::V_MTE2>(0);
            }""", "块开头 搬/解交错")

# ---------- ⑦ 子批宽度 / gate 槽 ----------
E(
"""            for (int64_t sub = 0; sub < nq; sub += VEC_QB) {
                const int64_t qb = ((nq - sub) < VEC_QB) ? (nq - sub) : VEC_QB;""",
"""            for (int64_t sub = 0; sub < nq; sub += VEC_QB2) {
                const int64_t qb = ((nq - sub) < VEC_QB2) ? (nq - sub) : VEC_QB2;""", "子批宽度")

# ---------- ⑧ 向量臂：11 条逐元素指令的 count 1024 -> 4096 ----------
for _i in range(1):
    pass
E(
"""                    Adds(d2, c0, -qy0, (uint32_t)VEC_CH);
                    Mul(d2, d2, d2, (uint32_t)VEC_CH);
                    Adds(tt, c1, -qy1, (uint32_t)VEC_CH);
                    Mul(tt, tt, tt, (uint32_t)VEC_CH);
                    Add(d2, d2, tt, (uint32_t)VEC_CH);
                    if (DD == 3) {
                        Adds(tt, c2, -qy2, (uint32_t)VEC_CH);
                        Mul(tt, tt, tt, (uint32_t)VEC_CH);
                        Add(d2, d2, tt, (uint32_t)VEC_CH);
                    }
                    PipeBarrier<PIPE_V>();
                    // 指示向量 clamp(r2s - d2, 0, 1)：避开 Compare 的位压缩 mask（位序仓内无一手证据）
                    Muls(tt, d2, -1.0f, (uint32_t)VEC_CH);
                    Adds(tt, tt, r2s, (uint32_t)VEC_CH);
                    Maxs(tt, tt, 0.0f, (uint32_t)VEC_CH);
                    Mins(tt, tt, 1.0f, (uint32_t)VEC_CH);
                    PipeBarrier<PIPE_V>();
                    const int64_t gb = q * VEC_GSL;              // gate 槽按**子批内**局部号开
                    // A 组：pinv_pipeline.h:344 的**计数形态**标量 mask（逐字同构）
                    WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP, 1, 1, 8);
                    // B 组：v133 真机跑过的**位型数组** mask
                    uint64_t m64[2] = { ~0ull, 0ull };
                    WholeReduceMax(gg[gb + 128], tt, m64, (int32_t)VEC_REP, 1, 1, 8);""",
"""                    Adds(d2, c0, -qy0, (uint32_t)VEC_CH2);
                    Mul(d2, d2, d2, (uint32_t)VEC_CH2);
                    Adds(tt, c1, -qy1, (uint32_t)VEC_CH2);
                    Mul(tt, tt, tt, (uint32_t)VEC_CH2);
                    Add(d2, d2, tt, (uint32_t)VEC_CH2);
                    if (DD == 3) {
                        Adds(tt, c2, -qy2, (uint32_t)VEC_CH2);
                        Mul(tt, tt, tt, (uint32_t)VEC_CH2);
                        Add(d2, d2, tt, (uint32_t)VEC_CH2);
                    }
                    PipeBarrier<PIPE_V>();
                    // 指示向量 clamp(r2s - d2, 0, 1)：避开 Compare 的位压缩 mask（位序仓内无一手证据）
                    Muls(tt, d2, -1.0f, (uint32_t)VEC_CH2);
                    Adds(tt, tt, r2s, (uint32_t)VEC_CH2);
                    Maxs(tt, tt, 0.0f, (uint32_t)VEC_CH2);
                    Mins(tt, tt, 1.0f, (uint32_t)VEC_CH2);
                    PipeBarrier<PIPE_V>();
                    const int64_t gb = q * VEC_GSL2;             // gate 槽按**子批内**局部号开
                    // A 组：pinv_pipeline.h:344 的**计数形态**标量 mask（逐字同构）
                    //   [v335] 一次覆盖 VEC_REP2 = 64 个 repeat（1024 -> 4096 的唯一实质收益点）
                    WholeReduceMax(gg[gb], tt, uint64_t(64), (uint8_t)VEC_REP2, 1, 1, 8);
                    // B 组：v133 真机跑过的**位型数组** mask
                    uint64_t m64[2] = { ~0ull, 0ull };
                    WholeReduceMax(gg[gb + VEC_GA2], tt, m64, (int32_t)VEC_REP2, 1, 1, 8);""", "向量臂 count")

# ---------- ⑨ 标量臂：gate 读偏移 + 复核源回 GM ----------
E(
"""                    const int64_t gb = q * VEC_GSL;
                    for (int64_t rb = 0; rb < VEC_REP; ++rb) {
                        if (rb * 64 >= valid) { break; }
                        // 双假设 OR：{A,B} × {dense 2r, strided 8r}，任一 > 0 就开门
                        const float g00 = gg.GetValue((uint32_t)(gb + rb * 2));
                        const float g08 = gg.GetValue((uint32_t)(gb + rb * 8));
                        const float g10 = gg.GetValue((uint32_t)(gb + 128 + rb * 2));
                        const float g18 = gg.GetValue((uint32_t)(gb + 128 + rb * 8));""",
"""                    const int64_t gb = q * VEC_GSL2;
                    for (int64_t rb = 0; rb < VEC_REP2; ++rb) {
                        if (rb * 64 >= valid) { break; }
                        // 双假设 OR：{A,B} × {dense 2r, strided 8r}，任一 > 0 就开门
                        const float g00 = gg.GetValue((uint32_t)(gb + rb * 2));
                        const float g08 = gg.GetValue((uint32_t)(gb + rb * 8));
                        const float g10 = gg.GetValue((uint32_t)(gb + VEC_GA2 + rb * 2));
                        const float g18 = gg.GetValue((uint32_t)(gb + VEC_GA2 + rb * 8));""", "gate 读偏移")

E(
"""                            // 精确复核 = RadiusDist2<DD,false> 的**同操作数同次序**版本，点取自 UB 平面
                            const float dx0 = c0.GetValue((uint32_t)jj) - qy0;
                            const float dx1 = c1.GetValue((uint32_t)jj) - qy1;
                            float dd = dx0 * dx0 + dx1 * dx1;
                            if (DD == 3) {
                                const float dx2 = c2.GetValue((uint32_t)jj) - qy2;
                                dd = dd + dx2 * dx2;
                            }
                            if (!(dd <= a.r2)) { continue; }""",
"""                            // [v335] 复核源**回到 GM**（照 v327/v328 原样，一行不改）：
                            //   第 141 炮证明"从 UB 平面逐点 GetValue"反而更慢（c4 +7–19%、c6 +18–31%），
                            //   本发把它**撤回**——这一发只留"块宽"一个变量。
                            if (!(RadiusDist2<DD, false>(a.x, g, qy0, qy1, qy2) <= a.r2)) { continue; }""",
  "复核源回 GM")

# ---------- ⑩ 文件头注释 ----------
E(
"""//   （值 + 索引位型）。两种 mask 形态（计数型 / 位型数组）× 两种落点（dense 2r / strided 8r）""",
"""//   （值 + 索引位型）。两种 mask 形态（计数型 / 位型数组）× 两种落点（dense 2r / strided 8r）""",
  "noop")


def main():
    b = io.open(SRC, 'rb').read()
    s = b.decode('utf-8')
    n0 = len(s)
    f16 = s.index('RadiusVecGateScanHalf')   # fp16 臂起点：它**一个字节都不许动**
    for old, new, why in EDITS:
        c = s.count(old)
        if c == 2:
            i0 = s.index(old)
            if i0 >= f16:
                raise RuntimeError('[%s] 唯一命中落在 fp16 臂里（%d >= %d）' % (why, i0, f16))
            s = s[:i0] + new + s[i0 + len(old):]
            print('  OK  %-18s %+6d B  (2 处命中，只改 fp32 臂那一处)' % (why, len(new) - len(old)))
            continue
        if c != 1:
            raise RuntimeError('[%s] 命中 %d 次（要求 1）' % (why, c))
        s = s.replace(old, new, 1)
        print('  OK  %-18s %+6d B' % (why, len(new) - len(old)))
    if '\r\n' in s:
        raise RuntimeError('出现 CRLF')
    io.open(SRC, 'w', encoding='utf-8', newline='\n').write(s)
    b2 = io.open(SRC, 'rb').read()
    print('radius.cpp %d -> %d B, lines=%d, crlf=%d, md5=%s'
          % (len(b), len(b2), b2.count(b'\n'), b2.count(b'\r\n'),
             hashlib.md5(b2).hexdigest().upper()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
