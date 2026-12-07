# -*- coding: utf-8 -*-
"""[v2135] 生成 `build/v2135_verify/_shim2135.h` = 冻结 `build/v2098_us4/shim2098.h`
   **原文逐字** + 追加官方「内置固定模式」`GatherMask` 重载（本地门禁专用，不进提交面）。

   为什么必须扩：v2125 的 D==2 解交错走的是**用户掩码模式**
   （`GatherMask(dst, src, pmsk, true, nacnt, {1,1,0,0}, rsv)`），本桩本来就有；
   而 v2135 改成**内置固定模式**（`uint8_t src1Pattern` 1/2 + Normal 模式），桩里没有这个重载。
   语义逐字沿用 `ops/radius/v1861-us4-gm12`（那一包自带 35 用例陷阱门，从未发炮）。

   注：不修改任何冻结文件；只读 `shim2098.h`、只写本目录。
"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h')
DST = os.path.join(ROOT, 'build', 'v2135_verify', '_shim2135.h')
# 第二张桩：`v2125_verify.part2_entry()`（入口矩阵 74 格）读的是 `build/research/2dtile/shim2dt.h`，
#   与 shim2098.h **不是同一个文件**（`ab.SHIM`），也必须补同一个重载，否则入口矩阵那几支
#   在 `_tu_entry_*.cpp` 里报 `no matching function for call to 'GatherMask'`。
SRC2 = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
DST2 = os.path.join(ROOT, 'build', 'v2135_verify', '_shim2dt_2135.h')

TAIL = r'''
// ===== [v2135 · 本地门禁补丁，**仅本机**；不进提交面、不改冻结文件] =====
//   官方「内置固定模式」GatherMask 重载（`uint8_t src1Pattern` 取 1..7）。
//   语义出处：`build/cb01/root/_api_GatherMask.txt`
//     · L196–L215：1 = 0101…（取偶数索引）、2 = 1010…（取奇数索引）；3~6 = 每 4 个取 1 个；7 = 全取。
//     · L221–L239：`reduceMode = false`（Normal）⇒ 每个 repeat 吃 256 Bytes
//       （T = float ⇒ 64 个元素），dst 得 32 个元素；`mask` 无效（必须传 0）。
//     · L226：`src0BlockStride` / `src0RepeatStride` 单位都是 32 B 的 DataBlock。
//     · L273–L275：`rsvdCnt` = 筛选后保留的元素个数。
//   ⚠️ 位置参数：本桩 `GatherMaskParams` 是 4 成员结构体，成员名与官方不同
//      （桩: src1Pattern/src0BlockStride/src0RepeatStride/src1RepeatStride，
//        官方: src0BlockStride/repeatTimes/src0RepeatStride/src1RepeatStride）
//      但**位置**一一对应 ⇒ 内核里的 `{1, greps, 8, 0}` 在两边同解。
template <typename T>
inline void GatherMask(LocalTensor<T> dst, const LocalTensor<T> &src, uint8_t src1Pattern,
                       bool reduceMode, uint32_t mask, GatherMaskParams p, uint64_t &rsvdCnt) {
    ++g_n_vec; ++g_n_gmsk;
    if (reduceMode || (mask != 0u) || (src1Pattern < 1u) || (src1Pattern > 7u) ||
        (p.src1Pattern != 1u) || (p.src0RepeatStride == 0u) ||
        (p.src0BlockStride == 0u) || (p.src1RepeatStride != 0u)) {
        fprintf(stderr,
                "G13ARG pat=%u red=%d mask=%u s0b=%u rep=%u s0r=%u s1r=%u\n",
                (unsigned)src1Pattern, (int)reduceMode, mask, (unsigned)p.src1Pattern,
                (unsigned)p.src0BlockStride, (unsigned)p.src0RepeatStride,
                (unsigned)p.src1RepeatStride);
    }
    const uint32_t rep = (uint32_t)p.src0BlockStride;          // 官方第 2 成员 repeatTimes
    const uint32_t adv = (uint32_t)p.src0RepeatStride * 8u;    // DataBlock -> 元素
    uint32_t w = 0u;
    for (uint32_t r = 0u; r < rep; ++r) {
        const uint32_t base = r * adv;
        for (uint32_t i = 0u; i < 64u; ++i) {
            bool take;
            if (src1Pattern == 1u)      { take = ((i & 1u) == 0u); }
            else if (src1Pattern == 2u) { take = ((i & 1u) == 1u); }
            else if (src1Pattern == 7u) { take = true; }
            else                        { take = ((i & 3u) == (uint32_t)(src1Pattern - 3u)); }
            if (take) { dst.p[w++] = src.p[base + i]; }
        }
    }
    rsvdCnt = (uint64_t)w;
}
'''


def one(src_path, dst_path, tag):
    src = io.open(src_path, encoding='utf-8').read()
    assert '\r' not in src, '%s 含 CR' % src_path
    assert 'src1Pattern' in src, '%s 结构与预期不符（成员名变了？）' % src_path
    assert 'uint16_t src0RepeatStride' in src and 'uint16_t src1RepeatStride' in src, \
        '%s 的 GatherMaskParams 不再是 4 成员位置对应形态' % src_path
    assert 'inline void GatherMask(LocalTensor<T> dst, const LocalTensor<T> &src, uint8_t' not in src, \
        '%s 已经有 pattern 重载了，先看一眼再改本脚本' % src_path
    # ⚠️ 两张桩的最后一行都是 `}  // namespace AscendC` ⇒ 新重载必须插在它**之前**，
    #    直接 append 会落在 namespace 外面（`LocalTensor` 未声明，TU 540 行处一片 error）。
    close = '\n}  // namespace AscendC\n'
    k = src.rfind(close)
    assert k > 0, '%s 里找不到 `}  // namespace AscendC` 收尾行' % src_path
    out = src[:k] + TAIL + src[k:]
    io.open(dst_path, 'w', encoding='utf-8', newline='\n').write(out)
    raw = open(dst_path, 'rb').read()
    o = io.open(dst_path, encoding='utf-8').read()
    ip = o.find('uint8_t src1Pattern,')
    ic = o.rfind('}  // namespace AscendC')
    assert 0 < ip < ic, '%s: pattern 重载跑到 namespace 外面了' % tag
    print('%s: written %d chars -> %d B, crlf=%d, pattern@%d < close@%d'
          % (tag, len(out), len(raw), raw.count(b'\r\n'), ip, ic))


def main():
    one(SRC, DST, '_shim2135.h')
    one(SRC2, DST2, '_shim2dt_2135.h')


if __name__ == '__main__':
    main()
