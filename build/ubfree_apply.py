# -*- coding: utf-8 -*-
"""v2354-ubal：把 `RadiusSmallDirect` 的 UB 布局从"静态最坏情况"改成"按运行时实算尺寸"。

只改 `op_kernel/radius.cpp` 里 RadiusSmallDirect 的偏移块 + 两处落到死区的绝对偏移：
  * L2372..L2436（1-based）整块替换为运行时 `cur` 布局；
  * `qv` 落点 `oIX + 4096u` → `oIX + tu*4`；
  * `pk32b` 落点 `oO1I + 8192u` → 新偏移 `oPKB`（消掉 oO1I 的 4 KB 死区）。
其余一个字不动。生成侧强制 `newline='\n'`。
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v2354-ubal')
P = os.path.join(PKG, 'op_kernel', 'radius.cpp')

NEW = r'''    //   ===== [v2354-ubal · 唯一变量] UB 布局：静态最坏情况 → 按运行时实算尺寸 =====
    //   本块只改**偏移**，不改任何 op / 门 / 数据流：所有张量的访问长度仍是原来的
    //   `al` / `tl` / `kk8` / `tot8`，只是把"它们真正需要的字节数"拿来排偏移。
    //   编译期上限 NB/NBB 仍保留，只用于 `uCap` 的 static_assert（不再决定偏移）。
    //   ⇒ µs 四格（n <= 2048）的实需远小于 166 016 B；ms 四格 `SMALL_US=0` ⇒ 本函数不实例化。
    constexpr uint32_t NB  = 2048u;                        // 点平面编译期上限（只进 static_assert）
    constexpr uint32_t NBB = 4096u;                        // [v1998] 批处理 float/bit 容量上限
    constexpr uint32_t YN  = 384u;                         // y 批量 DMA 槽（fp32 元素数）

    const uint32_t nvu   = (uint32_t)n;
    const uint32_t al    = (nvu + 63u) & ~63u;             // 点平面上界（64 lane 对齐）
    const uint32_t as    = (al + 255u) & ~255u;            // 批量段步长 ceil256(al)
    const int32_t  tot8i = (int32_t)tot8;                  // = nq*kk8（父包是 nq*kk）
    const uint32_t tu    = (uint32_t)tot8;                 // 发布行总 lane 数 <= 1024
    const uint32_t TbL   = ((NBB / as) > 4u) ? 4u : (NBB / as);
    const uint32_t tlm   = (((uint32_t)nq < TbL) ? (uint32_t)nq : TbL) * as;  // d2/tt 实需 lane
    const uint32_t szAl  = (al * 4u + 31u) & ~31u;
    const uint32_t szTlm = (tlm * 4u + 31u) & ~31u;
    const uint32_t szTu4 = (tu * 4u + 31u) & ~31u;
    const uint32_t szTu8 = (tu * 8u + 31u) & ~31u;
    const uint32_t szRaw = (al * (uint32_t)DD * 4u + 31u) & ~31u;
    const uint32_t szRawH= (al * (uint32_t)DD * 2u + 31u) & ~31u;
    const uint32_t szCQ  = (2u * tu * 4u + 31u) & ~31u;    // cS + qv（oIX 内复用）

    //   ---- 运行时偏移（32 B 对齐；同一张量被多视图复用的关系逐项保持原样）----
    const uint32_t oMK   = 0u;                             // 512 B：4096 bit 掩码（tl <= 4096）
    uint32_t cur = 512u;
    const uint32_t oC0   = cur; cur += szAl;
    const uint32_t oC1   = cur; cur += szAl;
    const uint32_t oC2   = cur; if constexpr (DD == 3) { cur += szAl; }
    const uint32_t oD2   = cur; cur += szTlm;              // 原 16 KB -> tlm*4
    const uint32_t oTT   = cur; cur += szTlm;              // 原 16 KB -> tlm*4
    //   ixs(al*4，仅 D=3 造) / pmsk(1 KB) / cS+qv(2*tu*4) 三者按"最大者"取槽（时序复用关系不变）
    const uint32_t szIx  = ((DD == 3) ? ((szAl > szCQ) ? szAl : szCQ)
                                      : ((1024u > szCQ) ? 1024u : szCQ));
    const uint32_t oIX   = cur; cur += szIx;
    const uint32_t oIXI  = cur; cur += szAl;               // ixf：al 个 float
    const uint32_t oRAW  = cur; cur += szRaw;              // 点数据 fp32：al*DD
    const uint32_t oRAWH = cur;
    if constexpr (FP16) { cur += (szRawH > (YN * 4u) ? szRawH : (YN * 4u)); }  // rawH + rawYf
    const uint32_t oO0I  = cur; cur += szTu4;              // o0i（tot8 个 int32）
    const uint32_t oO1I  = cur; cur += szTu4;              // o1i
    const uint32_t oPKB  = cur; cur += szTu4;              // pk32b（原 oO1I+8192 的死区，现独立成槽）
    const uint32_t oO0   = cur; cur += szTu8;              // o0l（tot8 个 int64）
    const uint32_t oO1   = cur; cur += szTu8;              // o1l
    const uint32_t oMKP  = cur; cur += 128u;               // 1024 bit 行掩码
    const uint32_t oPK32 = cur; cur += szTu4;
    const uint32_t oYDC  = cur; cur += 1536u;              // y 批量 DMA（YN*4）
    const uint32_t uEnd  = cur;

    //   ---- 编译期最坏情况（al=2048 / tu=1024 / tlm=4096 / FP16&D=3）+ 运行时自检 ----
    constexpr uint32_t CAP_AL   = (NB * 4u + 31u) & ~31u;
    constexpr uint32_t CAP_TLM  = (NBB * 4u + 31u) & ~31u;
    constexpr uint32_t CAP_TU4  = (1024u * 4u + 31u) & ~31u;
    constexpr uint32_t CAP_TU8  = (1024u * 8u + 31u) & ~31u;
    constexpr uint32_t CAP_RAW  = (NB * (uint32_t)DD * 4u + 31u) & ~31u;
    constexpr uint32_t CAP_RAWH = (NB * (uint32_t)DD * 2u + 31u) & ~31u;
    constexpr uint32_t CAP_IX   = (CAP_AL > (2u * 1024u * 4u)) ? CAP_AL : (2u * 1024u * 4u);
    constexpr uint32_t uCap =
        512u + 2u * CAP_AL + ((DD == 3) ? CAP_AL : 0u) + 2u * CAP_TLM + CAP_IX + CAP_AL +
        CAP_RAW + (FP16 ? ((CAP_RAWH > (YN * 4u)) ? CAP_RAWH : (YN * 4u)) : 0u) +
        3u * CAP_TU4 + 2u * CAP_TU8 + 128u + CAP_TU4 + 1536u;
    static_assert(uCap <= 188u * 1024u, "v2354: RadiusSmallDirect UB 最坏情况越界");
    if (uEnd > 188u * 1024u) { return false; }             // 运行时兜底：与静态上限同界
    static_assert(NBB * 4u == 16384u, "v1998: oD2/oTT 各 16 KB = 4096 float");
    static_assert((NBB >> 5u) * 4u == 512u, "v1998: oMK 512 B = 4096 bit 掩码");
    static_assert(NBB <= NB * 2u, "v1998: 批缓冲不得越过 4096");
    static_assert(YN * 4u <= 24576u, "v2006: rawY 越过 oRAW 的 24 KB");
    static_assert(YN * 2u <= 12288u, "v2006: rawYu 越过 oRAWH 的 12 KB");
    static_assert(YN * 4u <= 1536u, "v2025: oYDC 装不下 YN 个 fp32");
    static_assert(YN * 2u <= 1536u, "v2025: oYDC 装不下 YN 个 fp16");

    LocalTensor<uint8_t>  mk8  (TPosition::VECCALC, oMK,   512u);
    LocalTensor<float>    c0   (TPosition::VECCALC, oC0,   NB);
    LocalTensor<float>    c1   (TPosition::VECCALC, oC1,   NB);
    LocalTensor<float>    c2   (TPosition::VECCALC, oC2,   NB);
    LocalTensor<float>    d2   (TPosition::VECCALC, oD2,   NBB);
    LocalTensor<float>    tt   (TPosition::VECCALC, oTT,   NBB);
    LocalTensor<uint32_t> ix   (TPosition::VECCALC, oIX,   NB);
    LocalTensor<int32_t>  ixs  (TPosition::VECCALC, oIX,   NB);
    LocalTensor<float>    ixf  (TPosition::VECCALC, oIXI,  NB);
    LocalTensor<float>    raw  (TPosition::VECCALC, oRAW,  NB * 3u);
    LocalTensor<half>     rawH (TPosition::VECCALC, oRAWH, NB * 3u);
    LocalTensor<int32_t>  o0i  (TPosition::VECCALC, oO0I,  1024u);
    LocalTensor<int32_t>  o1i  (TPosition::VECCALC, oO1I,  3072u);
    LocalTensor<int64_t>  o0l  (TPosition::VECCALC, oO0,   1024u);
    LocalTensor<int64_t>  o1l  (TPosition::VECCALC, oO1,   1024u);
    LocalTensor<uint8_t>  mkp  (TPosition::VECCALC, oMKP,  128u);
    LocalTensor<int32_t>  mkpi (TPosition::VECCALC, oMKP,  32u);
    LocalTensor<uint32_t> mkpu (TPosition::VECCALC, oMKP,  32u);
    LocalTensor<int32_t>  pk32 (TPosition::VECCALC, oPK32, 1024u);
    LocalTensor<float>    rawY (TPosition::VECCALC, oYDC,  YN);
    LocalTensor<uint16_t> rawYu(TPosition::VECCALC, oYDC,  YN);
    LocalTensor<half>     rawYh(TPosition::VECCALC, oYDC,  YN);  //   [v2054] `oYDC` 的 half 视图（`Cast` 源）
    LocalTensor<float>    rawYf(TPosition::VECCALC, oRAWH, YN);  //   [v2054] y 的 fp32 落点（`Cast(raw,rawH)` 后 `oRAWH` 已死）
    LocalTensor<int32_t>  pmsk (TPosition::VECCALC, oIX,   256u);
'''


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    raw = open(P, 'rb').read()
    assert b'\r\n' not in raw, '输入已是 CRLF'
    s = raw.decode('utf-8')
    lines = s.split('\n')
    assert lines[2371].startswith('    //   ===== [v1998'), lines[2371][:60]
    assert lines[2435].startswith('    const int32_t  tot8i'), lines[2435][:60]
    new_lines = NEW.split('\n')
    if new_lines and new_lines[-1] == '':
        new_lines = new_lines[:-1]
    out = lines[:2371] + new_lines + lines[2436:]
    s2 = '\n'.join(out)
    # qv 落点：4096 -> tu*4（oIX 内紧随 cS 之后）
    old_qv = 'LocalTensor<float> qv  (TPosition::VECCALC, oIX + 4096u, 1024u);'
    new_qv = 'LocalTensor<float> qv  (TPosition::VECCALC, oIX + (uint32_t)(tu * 4u), 1024u);'
    assert s2.count(old_qv) == 1, s2.count(old_qv)
    s2 = s2.replace(old_qv, new_qv)
    # pk32b 落点：oO1I+8192 死区 -> 独立槽 oPKB
    old_pk = 'LocalTensor<int32_t> pk32b(TPosition::VECCALC, oO1I + 8192u, 1024u);'
    new_pk = 'LocalTensor<int32_t> pk32b(TPosition::VECCALC, oPKB, 1024u);'
    assert s2.count(old_pk) == 1, s2.count(old_pk)
    s2 = s2.replace(old_pk, new_pk)
    data = s2.encode('utf-8')
    with open(P, 'wb') as f:
        f.write(data)
    # 体检
    raw2 = open(P, 'rb').read()
    txt = raw2.decode('utf-8')
    ctl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
    print('file bytes', len(raw2), 'md5', md5(raw2))
    print('CRLF', raw2.count(b'\r\n'), 'BOM', raw2[:3] == b'\xef\xbb\xbf', 'CTRL', len(ctl), 'U+FFFD', txt.count('\ufffd'))
    assert raw2.count(b'\r\n') == 0 and not raw2[:3] == b'\xef\xbb\xbf' and not ctl and '\ufffd' not in txt


if __name__ == '__main__':
    main()
