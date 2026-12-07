# -*- coding: utf-8 -*-
"""[v775-pairread] 从 v773 生成：命中下标成对取出（一次 64 bit V→S 换两个命中）。

唯一变量：所有"逐命中标量取出"的循环改为"一次 int64 读 → 拆两半"，
         顺带把 cells 臂里每命中重算的 `i*a.k` 提到循环外。
命中集合、顺序、first-K 截断、空槽 (-1,-1) 全部与 v773 逐字节相同。
"""
import hashlib
import pathlib
import shutil

BASE = "v773-gridhoist"
NEW = "v775-pairread"
SRC = pathlib.Path(f"ops/radius/{BASE}")
DST = pathlib.Path(f"ops/radius/{NEW}")


def rep(text, old, new, tag):
    n = text.count(old)
    assert n == 1, f"{tag}: 期望出现 1 次，实际 {n} 次"
    return text.replace(old, new)


# ---------- 1. cells 臂：RadiusCellExact 的逐命中取出 ----------
CELL_OLD = "\n".join([
    '        auto ids = u.hits.ReinterpretCast<float>();',
    '        for (int j=0; j<(int)nh && count<a.k; ++j) {',
    '            int id = (int)ids.GetValue(j);',
    '            if (id<0 || (a.ignSame && id==i)) { continue; }',
    '            a.o0[i*a.k+count] = i;',
    '            a.o1[i*a.k+count] = id;',
    '            ++count;',
    '        }',
])

CELL_NEW = "\n".join([
    '        // ===== [v775 · 本包唯一变量] 命中取出成对化 =====',
    '        //   原来每个命中一次 32 bit `GetValue`（真机 ≈20 cycle 串行延迟，§0.1 记的"逐命中取出 0.7 µs/格"就是它）；',
    '        //   `u.hits` 里相邻两条命中是连续 int32 且基址 8 B 对齐 ⇒ 一次 64 bit 读换两个，拆两半全是标量位运算。',
    '        //   顺带把 `i*a.k`（原来每命中一次 int64 乘）提到循环外。',
    '        //   命中集合 / 扫描序 / first-K 截断 / 空槽 (-1,-1) 与 v773 逐字节相同（`jg` 双槽块只在本查询还差 ≥2 槽时走）。',
    '        const int64_t base = i * a.k;',
    '        auto ids2 = u.hits.ReinterpretCast<int64_t>();',
    '        const int nhi = (int)nh;',
    '        int j = 0;',
    '        for (; j + 1 < nhi && count + 1 < a.k; j += 2) {',
    '            const int64_t pr = ids2.GetValue((uint32_t)(j >> 1));',
    '            int id = (int)RadiusBitsToFloat((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL));',
    '            if (id >= 0 && !(a.ignSame && id == i)) { a.o0[base+count]=i; a.o1[base+count]=id; ++count; }',
    '            id = (int)RadiusBitsToFloat((uint32_t)((uint64_t)pr >> 32));',
    '            if (id >= 0 && !(a.ignSame && id == i)) { a.o0[base+count]=i; a.o1[base+count]=id; ++count; }',
    '        }',
    '        for (; j < nhi && count < a.k; ++j) {',
    '            const int64_t pr = ids2.GetValue((uint32_t)(j >> 1));',
    '            const int id = (j & 1) ? (int)RadiusBitsToFloat((uint32_t)((uint64_t)pr >> 32))',
    '                                   : (int)RadiusBitsToFloat((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL));',
    '            if (id < 0 || (a.ignSame && id == i)) { continue; }',
    '            a.o0[base+count]=i; a.o1[base+count]=id; ++count;',
    '        }',
])


def grid_old(ind):
    """grid 臂命中取出双支（ind = 'if (a.ignSame)' 前的缩进）。"""
    s = ind
    b = s + "    "
    c = b + "    "
    return "\n".join([
        f'{s}if (a.ignSame) {{',
        f'{b}for (int64_t r = 0; r < nh && cntq < kk; ++r) {{',
        f'{c}const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));',
        f'{c}if (g == qi) {{ continue; }}',
        f'{c}RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);',
        f'{c}++cntq;',
        f'{b}}}',
        f'{s}}} else {{',
        f'{b}for (int64_t r = 0; r < nh && cntq < kk; ++r) {{',
        f'{c}const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));',
        f'{c}RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);',
        f'{c}++cntq;',
        f'{b}}}',
        f'{s}}}',
    ])


def grid_new(ind):
    s = ind
    b = s + "    "
    c = b + "    "
    d = c + "    "
    half = "(int32_t)(DD * 4)"
    g0 = f'nbase + (int64_t)((int32_t)((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL)) / {half})'
    g1 = f'nbase + (int64_t)((int32_t)((uint32_t)(((uint64_t)pr) >> 32)) / {half})'
    L = [
        f'{s}// [v775] 成对取出：`sel` 里相邻两条命中是连续 int32，一次 64 bit V→S 换两个。',
        f'{s}auto sel2 = sel.ReinterpretCast<int64_t>();',
        f'{s}if (a.ignSame) {{',
        f'{b}int64_t r = 0;',
        f'{b}for (; r + 1 < nh && cntq + 1 < kk; r += 2) {{',
        f'{c}const int64_t pr = sel2.GetValue((uint32_t)(r >> 1));',
        f'{c}int64_t g = {g0};',
        f'{c}if (g != qi) {{ RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq; }}',
        f'{c}g = {g1};',
        f'{c}if (g != qi) {{ RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq; }}',
        f'{b}}}',
        f'{b}for (; r < nh && cntq < kk; ++r) {{',
        f'{c}const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / {half});',
        f'{c}if (g == qi) {{ continue; }}',
        f'{c}RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);',
        f'{c}++cntq;',
        f'{b}}}',
        f'{s}}} else {{',
        f'{b}int64_t r = 0;',
        f'{b}for (; r + 1 < nh && cntq + 1 < kk; r += 2) {{',
        f'{c}const int64_t pr = sel2.GetValue((uint32_t)(r >> 1));',
        f'{c}int64_t g = {g0};',
        f'{c}RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;',
        f'{c}g = {g1};',
        f'{c}RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;',
        f'{b}}}',
        f'{b}for (; r < nh && cntq < kk; ++r) {{',
        f'{c}const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / {half});',
        f'{c}RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);',
        f'{c}++cntq;',
        f'{b}}}',
        f'{s}}}',
    ]
    assert d not in L  # 只做缩进一致性提醒
    return "\n".join(L)


def main():
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = DST / "op_kernel" / "radius.cpp"
    src = kp.read_bytes()
    assert b"\r\n" not in src, "基线里出现 CRLF"
    text = src.decode("utf-8")
    old_md5 = hashlib.md5(src).hexdigest().upper()

    text = rep(text, CELL_OLD, CELL_NEW, "cells-arm")
    text = rep(text, grid_old(" " * 20), grid_new(" " * 20), "grid-arm-nonseg")
    text = rep(text, grid_old(" " * 24), grid_new(" " * 24), "grid-arm-seg")

    out = text.encode("utf-8")
    assert b"\r\n" not in out, "生成物里出现 CRLF"
    kp.write_bytes(out)
    print(f"base md5 {old_md5}  {len(src)} B")
    print(f"new  md5 {hashlib.md5(out).hexdigest().upper()}  {len(out)} B  ({len(out)-len(src):+d})")


if __name__ == "__main__":
    main()
