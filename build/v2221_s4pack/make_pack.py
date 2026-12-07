# -*- coding: utf-8 -*-
"""v2221-s4pack-c4dma 生成器（只新建 ops/radius/v2221-s4pack-c4dma/ 与本目录）。

血统 = `ops/radius/v2220-harvest-pack`（T77 判题读数 8/8，c6 179.860 µs / c3 63.605 µs）。

本包 = v2220 **减** E2（`v2195` batchtail：T77 判题机 `qTailB` 触发 0 次，结构性死码，−3 736 B）
              **加** #3（`v2216` L1：阶段 4 fp16 档把 (x, y) 打包成 1 个 4 B 字 ⇒ 3 次 GM 标量存降 2 次）

#4（`v2214` §7 C：固定 64 槽 + 分段向量 DMA 写回）**未合入**：工程前提与本题的点分区拓扑矛盾，
逐条论证见包内 `NOTES.md` §5。

所有改动都是「整块文本替换」，每个 old 块都断言在目标文件里**恰好出现一次**；
写文件一律 newline='\\n'。
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = 'v2221-s4pack-c4dma'
SRC = 'v2220-harvest-pack'
V2195 = 'v2195-c4-batchtail'
V2217 = 'v2217-c4c5-ignlane'
DSTDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

FILES = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']


def read(pkg, rel):
    with io.open(os.path.join(ROOT, 'ops', 'radius', pkg, rel),
                 encoding='utf-8', newline='') as f:
        return f.read()


def lines_of(pkg, rel):
    return read(pkg, rel).split('\n')


def once_replace(text, old, new, tag):
    n = text.count(old)
    assert n == 1, '%s: old 块命中 %d 次（必须 1 次）: %r' % (tag, n, old[:80])
    print('  [%-18s] old %5d 行 → new %5d 行（%+5d 行 / %+6d B）' %
          (tag, old.count('\n') + 1, new.count('\n') + 1,
           new.count('\n') - old.count('\n'),
           len(new.encode('utf-8')) - len(old.encode('utf-8'))))
    return text.replace(old, new)


def main():
    k = lines_of(SRC, 'op_kernel/radius.cpp')          # 1-based 访问 = k[i-1]
    v2195 = lines_of(V2195, 'op_kernel/radius.cpp')
    v2217 = lines_of(V2217, 'op_kernel/radius.cpp')
    text = '\n'.join(k)

    print('源包: %s（%d 行）' % (SRC, len(k)))

    # ---------------- 减 E2：把 v2195 的 148 行块换回 v2217 的 105 行原文 ----------------
    e2_new = '\n'.join(v2195[4901 - 1:5048])           # v2220 里现在的内容
    e2_old = '\n'.join(v2217[5037 - 1:5141])           # 还原目标
    assert e2_new.split('\n')[0].strip() == '} else {', e2_new.split('\n')[0]
    assert 'v2195' in e2_new and 'qTailB' in e2_new, 'E2 块内容不符'
    assert 'v2195' not in e2_old and 'qTailB' not in e2_old, 'v2217 还原块不应含 E2'
    text = once_replace(text, e2_new, e2_old, 'DEL-E2')

    # ---------------- #3 甲：GM 别名（打包面 = 旧两面字节和）----------------
    old = '    __gm__ float *pSX = reinterpret_cast<__gm__ float *>(b0 + sxOff);\n'
    new = ('    // ===== [v2221 · S4PACK] fp16 档的 (x, y) 打包面：1 个 4 B 面替代两个 2 B 面 =====\n'
           '    //   `[sxOff, sxOff + 4n)` 恰好等于旧 `hSX`(`[sxOff,+2n)`) + `hSY`(`[syOff,+2n)`) 的字节并集\n'
           '    //   （`syOff == sxOff + 2n`）⇒ `o0` 的布局、`sjOff` 起点、`workspace` 逐字节未变。\n'
           '    __gm__ uint32_t *pXY = reinterpret_cast<__gm__ uint32_t *>(b0 + sxOff);\n'
           '    __gm__ float *pSX = reinterpret_cast<__gm__ float *>(b0 + sxOff);\n')
    text = once_replace(text, old, new, 'XY-alias')

    old = '    gSX.SetGlobalBuffer(pSX); gSY.SetGlobalBuffer(pSY); gSZ.SetGlobalBuffer(pSZ); gSJ.SetGlobalBuffer(pSJ);\n'
    new = (old +
           '    GlobalTensor<uint32_t> gXY;                                     // [v2221] f16s 打包面\n'
           '    gXY.SetGlobalBuffer(pXY);\n')
    text = once_replace(text, old, new, 'XY-gtensor')

    # ---------------- #3 乙：UB 里的解交错字节坡道（只与下标有关 ⇒ 每核建一次）----------------
    old = '    LocalTensor<int32_t>  cOff {TPosition::VECCALC, 0 * ccap * 4, ccap};   // 格全局起点（紧排）\n'
    new = ('    // ===== [v2221 · S4PACK] `half2` 打包面的解交错坡道（`Gather` 的索引是**字节**偏移）=====\n'
           '    //   `rE[i] = 8i` 配 `base = 0 B` 取 x、配 `base = 4 B` 取 y —— 本文件既有写法\n'
           '    //   （L518/L659/L1742 的「第 1 分量（基址 4 B）」）⇒ **只需要一条坡道**。\n'
           '    //   `f16s` 的定义链是 `F16P = (DD == 2) && FP16` ⇒ 只有 `DD==2` 模板会建/读它；\n'
           '    //   `DD==3` 档把 `oRM` 别名到 `ppx`、`ubEndR == ubEnd`（零 UB 增量、零新语义）。\n'
           '    static constexpr int rampL  = 512;                       // 坡道长度 = 每次解交错的 half2 lane 数\n'
           '    static constexpr int oRM    = (DD == 2) ? ubEnd : oPX;\n'
           '    static constexpr int ubEndR = (DD == 2) ? (oRM + rampL * 4) : ubEnd;   // 188928 + 2048 = 190976\n'
           '    LocalTensor<int32_t>  rmp {TPosition::VECCALC, oRM, rampL};            // [v2221] 解交错坡道\n'
           + old)
    text = once_replace(text, old, new, 'XY-ub')

    old = 'static_assert(RadiusCsrUB<2>::ubEnd == 188928, "v2045 DD==2 UB peak must equal v2043");\n'
    new = (old +
           'static_assert(RadiusCsrUB<2>::oRM == RadiusCsrUB<2>::ubEnd, "v2221 ramp tail starts at the v2174 peak");\n'
           'static_assert(RadiusCsrUB<2>::ubEndR <= 192512, "v2221 ramp tail inside the 188 KB self-imposed line");\n')
    text = once_replace(text, old, new, 'XY-ub-assert')

    # ---------------- #3 丙：阶段 4 逐点写（3 存 → 2 存）----------------
    old = ('            if (f16s) {                               // [v2102] 半精度面（仅 D=2/fp16 档）；fp32 档一字未动\n'
           '                hSX[(uint32_t)dst] = RadiusHalfFromFloat<half>(vx);\n'
           '                hSY[(uint32_t)dst] = RadiusHalfFromFloat<half>(vy);\n'
           '            } else {\n')
    new = ('            if (f16s) {                               // [v2221 · S4PACK] (x, y) 打包成 1 个 4 B 字\n'
           '                //   x 低 16 位 / y 高 16 位，与旧 `hSX`/`hSY` 两个 half 面**逐位同值**\n'
           '                //   （同一个 `RadiusF32ToF16Bits`）⇒ 逐点 GM 标量存 3 次（x + y + j）降到 2 次（打包 + j）。\n'
           '                pXY[(uint32_t)dst] = (uint32_t)RadiusF32ToF16Bits(vx) |\n'
           '                                     ((uint32_t)RadiusF32ToF16Bits(vy) << 16);\n'
           '            } else {\n')
    text = once_replace(text, old, new, 'S4-store')

    # ---------------- #3 丁：阶段 5 坡道预建（每核一次，不在格组循环里）----------------
    old = '    for (int32_t c = cB; c < cE; ++c) {\n        const int32_t cLo = (int32_t)u.qOff.GetValue((uint32_t)c);\n'
    new = ('    // ===== [v2221 · S4PACK] 解交错字节坡道 `u.rmp[i] = 8i`（i < rampL），每核只建一次 =====\n'
           '    //   只与下标有关、与数据无关 ⇒ 不能在格组循环里重建（c3 一组 ~26 格，重建会把收益吃光）。\n'
           '    if (f16s) {\n'
           '        for (int32_t j = 0; j < 8; ++j) { u.rmp.SetValue((uint32_t)j, (int32_t)(j * 8)); }\n'
           '        PipeBarrier<PIPE_ALL>();                       // S 写坡道 → V 倍长 `Adds`\n'
           '        for (int32_t sp = 8; sp < RadiusCsrUB<DD>::rampL; sp <<= 1) {\n'
           '            Adds(u.rmp[(uint32_t)sp], u.rmp[0], (int32_t)(sp * 8), (uint32_t)sp);\n'
           '            PipeBarrier<PIPE_V>();                     // 相邻 UB 读写（纪律 0）\n'
           '        }\n'
           '        PipeBarrier<PIPE_ALL>();                       // V 写坡道 → 阶段 5 的 `Gather` 读\n'
           '    }\n'
           + old)
    text = once_replace(text, old, new, 'XY-ramp')

    # ---------------- #3 戊：阶段 5 fp16 池装填（一面 DMA + Cast/Gather 解交错）----------------
    i0, i1 = 4964, 5027                                  # 1-based 闭区间 = `} else if (f16s) {` .. pSJ 循环尾
    blk = k[i0 - 1:i1]
    assert blk[0].strip() == '} else if (f16s) {', blk[0]
    assert blk[-1].strip() == '}', blk[-1]
    assert 'v2118' in blk[1] and 'hcap = 4096' in '\n'.join(blk), '阶段 5 fp16 块内容不符'
    old5 = '\n'.join(blk)
    new5 = '\n'.join([
        '            } else if (f16s) {',
        '                // ===== [v2221 · S4PACK] half2 面池装填：一个 4 B 面 DMA + 向量化解交错 =====',
        '                //   阶段 4 已把 (x, y) 打包成一个 4 B 字，所以这里只搬**一个**面：',
        '                //   `[sxOff, sxOff + 4n)` 恰好是旧 `hSX`/`hSY` 两个 `2n` 面的字节和',
        '                //   ⇒ `o0` 布局 / `sjOff` 起点 / `workspace` 逐字节未变。',
        '                //   解交错：`Cast` 成 `2*ch` 个**交错** fp32（落 `u.ppz` —— `DD==2` 全程死区，',
        '                //   与 `cidA` 别名但阶段 2/4 已用完），再用预建坡道各 `Gather` 一次：',
        '                //   `base = 0 B` 取 x、`base = 4 B` 取 y。',
        '                //   `Cast`/`Gather` 只写到 `bulk = ccnt & ~7` lane ⇒ 池里 `[ccnt, roundup8(ccnt))`',
        '                //   仍是 `POISON`（与 fp32 档同语义）；`bulk` 之后 ≤7 点用 UB 标量补。',
        '                const int32_t hcap2 = 4096;                    // `u.row32` 的 32 位视图容量（= pcap 个 half2）',
        '                const int32_t CH = RadiusCsrUB<DD>::rampL;     // 每块解交错的 half2 lane 数 = 坡道长度',
        '                LocalTensor<uint32_t> p32 = u.row32.template ReinterpretCast<uint32_t>();',
        '                LocalTensor<uint32_t> rE = u.rmp.template ReinterpretCast<uint32_t>();',
        '                int32_t so[28]; int32_t dof[28];',
        '                int32_t cst[28];',
        '                for (int32_t s = 0; s < nsl; ++s) {',
        '                    cst[s] = u.cOff.GetValue((uint32_t)sCell[s]);',
        '                }',
        '                int32_t s0 = 0, wrg = 0;',
        '                while (s0 < nsl) {',
        '                    int32_t s1 = s0, tot = 0;',
        '                    while (s1 < nsl) {',
        '                        const int32_t need = (sCnt[s1] + 7) & ~7;',
        '                        if (s1 > s0 && (tot + need) > hcap2) { break; }',
        '                        tot += need; ++s1;',
        '                    }',
        '                    {',
        '                        int32_t acc = 0, w2 = wrg;',
        '                        for (int32_t s = s0; s < s1; ++s) {',
        '                            so[s - s0] = acc; dof[s - s0] = w2;',
        '                            acc += (sCnt[s] + 7) & ~7;',
        '                            w2  += (sCnt[s] + 7) & ~7;',
        '                        }',
        '                        wrg = w2;',
        '                    }',
        '                    for (int32_t s = s0; s < s1; ++s) {',
        '                        DataCopy(p32[so[s - s0]], gXY[(uint32_t)cst[s]],',
        '                                 (uint32_t)((sCnt[s] + 7) & ~7));      // 长度恒 32 B 整数倍',
        '                    }',
        '                    PipeBarrier<PIPE_ALL>();             // MTE2 落地 -> V/S 读 staging',
        '                    for (int32_t s = s0; s < s1; ++s) {',
        '                        const int32_t ccnt = sCnt[s];',
        '                        const int32_t bulk = ccnt & ~7;   // 只覆写真实 lane（间隙保投毒）',
        '                        const int32_t sp0 = 2 * so[s - s0];      // staging 的 half lane 起点',
        '                        const int32_t dp0 = dof[s - s0];',
        '                        for (int32_t t0 = 0; t0 < bulk; t0 += CH) {',
        '                            const int32_t ch = ((bulk - t0) < CH) ? (bulk - t0) : CH;',
        '                            Cast(u.ppz, hPl[sp0 + 2 * t0], RoundMode::CAST_NONE, (uint32_t)(2 * ch));',
        '                            PipeBarrier<PIPE_V>();               // Cast 写 scratch -> Gather 读',
        '                            Gather(u.ppx[dp0 + t0], u.ppz, rE, 0u, (uint32_t)ch);',
        '                            Gather(u.ppy[dp0 + t0], u.ppz, rE, 4u, (uint32_t)ch);',
        '                            PipeBarrier<PIPE_V>();               // Gather 读 scratch -> 下块 Cast 覆写',
        '                        }',
        '                        for (int32_t t = bulk; t < ccnt; ++t) {',
        '                            const uint32_t wv = p32.GetValue((uint32_t)(so[s - s0] + t));',
        '                            u.ppx.SetValue((uint32_t)(dp0 + t),',
        '                                           RadiusHalf2Float((uint16_t)(wv & 0xFFFFu)));',
        '                            u.ppy.SetValue((uint32_t)(dp0 + t),',
        '                                           RadiusHalf2Float((uint16_t)(wv >> 16)));',
        '                        }',
        '                    }',
        '                    PipeBarrier<PIPE_ALL>();             // S/V 读完 staging -> 下一组 MTE2 覆写',
        '                    s0 = s1;',
        '                }',
        '                int32_t wrj = 0;                                  // pSJ（fp32）原样逐格 DMA',
        '                for (int32_t s = 0; s < nsl; ++s) {',
        '                    const int32_t ccnt = sCnt[s];',
        '                    const int32_t cstart = cst[s];',
        '                    DataCopyPad(u.ppj[wrj], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);',
        '                    wrj += (ccnt + 7) & ~7;',
        '                }',
    ])
    text = once_replace(text, old5, new5, 'S5-load')

    # ---------------- 断言：E1/E3 在、E2 没了 ----------------
    assert 'const int32_t as = ((DD == 2) && FP16 && (al > 0u))' in text, 'E1 丢了'
    assert text.count('C4BATCH') == 0 and text.count('qTailB') == 0, 'E2 没删干净'
    assert 'v2141' in text, 'E3 丢了'
    assert text.count('pXY') == 3, 'pXY 出现 %d 次' % text.count('pXY')
    assert text.count('gXY') == 3, 'gXY 出现 %d 次' % text.count('gXY')
    assert 'LocalTensor<uint32_t> rE = u.rmp.template ReinterpretCast<uint32_t>();' in text, 'S5 未用坡道'
    assert 'Adds(u.rmp[(uint32_t)sp], u.rmp[0], (int32_t)(sp * 8), (uint32_t)sp);' in text, '坡道未预建'

    # ---------------- 写盘 ----------------
    # ⚠️ 只覆盖 4 个提交文件；**不要 rmtree 整个包目录** —— 包里的 `NOTES.md` 是手工写的，
    #    2026-12-02 22:1x 就因为这里 rmtree 把刚写好的 NOTES.md 删掉过一次。
    if os.path.isdir(DSTDIR) and os.path.exists(os.path.join(DSTDIR, 'NOTES.md')):
        print('保留已有 NOTES.md: %s' % os.path.join(DSTDIR, 'NOTES.md'))
    os.makedirs(os.path.join(DSTDIR, 'op_host'), exist_ok=True)
    os.makedirs(os.path.join(DSTDIR, 'op_kernel'), exist_ok=True)
    tot = 0
    for rel in FILES:
        data = text if rel == 'op_kernel/radius.cpp' else read(SRC, rel)
        with io.open(os.path.join(DSTDIR, rel), 'w', encoding='utf-8', newline='\n') as f:
            f.write(data)
        b = data.encode('utf-8')
        tot += len(b)
        print('  %-30s %7d B  md5 %s  CR=%d  LF=%d' %
              (rel, len(b), hashlib.md5(b).hexdigest(), data.count('\r'), data.count('\n')))
    print('  4 文件合计 %d B（红线 < 390000，余 %d）' % (tot, 390000 - tot))
    assert tot < 390000
    print('RESULT: WROTE %s' % DSTDIR)


if __name__ == '__main__':
    main()
