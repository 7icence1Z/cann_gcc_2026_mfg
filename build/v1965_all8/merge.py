# -*- coding: utf-8 -*-
# [v1965-all8-breakthrough] 4 路正交合成脚本（只新建 ops/radius/v1965-all8-breakthrough/**）
#   base = ops/radius/v1961-c4-novs（已含 v1923 / v1930 / v1942 / v1961）
#   合入 = v1962(c3 cells) + v1960(c6 cells，含 64/32 B 真机对齐修正) + v1963(us4 anyk)
#          + v1950 的 [A] SMALL_US 直通入口 + [B] v1931 隐藏点 fp16 seg 向量臂
import os

ROOT = r'D:\cann_gcc_2026_mfg'
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = os.path.join(OPS, 'v1961-c4-novs')
OUT = os.path.join(OPS, 'v1965-all8-breakthrough')
K = 'op_kernel/radius.cpp'


def rd(p):
    t = open(p, encoding='utf-8', newline='').read()
    assert '\r' not in t, 'CR found in %s' % p
    return t


def sub1(t, old, new, tag):
    n = t.count(old)
    assert n == 1, '[%s] anchor count=%d' % (tag, n)
    return t.replace(old, new)


base = rd(os.path.join(BASE, K))
v62 = rd(os.path.join(OPS, 'v1962-c3-cells', K))
v60 = rd(os.path.join(OPS, 'v1960-c6-cells', K))
v63 = rd(os.path.join(OPS, 'v1963-us4-anyk', K))
v50 = rd(os.path.join(OPS, 'v1950-clean-combo', K))

t = base

# ---------------------------------------------------------------- merge 1: v1962 c3 cells
i0 = v62.index('// ===== [v1962 · 本包唯一变量] c3 档')
i1 = v62.index('template<int DD, bool FP16>\n__aicore__ inline bool RadiusQueryCells(', i0)
c3fn = v62[i0:i1]
t = sub1(t, 'template<int DD, bool FP16>\n__aicore__ inline bool RadiusQueryCells(',
         c3fn + 'template<int DD, bool FP16>\n__aicore__ inline bool RadiusQueryCells(', 'c3-fn')

i0 = v62.index('    //   [v1962] c3 档（fp16·D=2·!ignSame，判据见 `RadiusC3CellsTier`）**强制 40 格**')
i1 = v62.index('    int width[3];', i0)
ncnew = v62[i0:i1]
t = sub1(t, '    const int nc = (a.n > 32768) ? 40 : 80;\n', ncnew, 'c3-nc')

i0 = v62.index('        // ===== [v1962 · 本包唯一变量] c3 档破例放行 =====')
i1 = v62.index('        if (a.bx == 1 && a.by == 1 && armWorth &&', i0)
awnew = v62[i0:i1]
t = sub1(t, '        if (a.bx == 1 && a.by == 1 && armWorth &&',
         awnew + '        if (a.bx == 1 && a.by == 1 && armWorth &&', 'c3-armworth')

# ---------------------------------------------------------------- merge 2: v1960 c6 cells
i0 = v60.index('// ================= [v1960 · 本包唯一新增]')
i1 = v60.index('#endif  // RADIUS_HAVE_VEC', i0)
c6blk = v60[i0:i1]
mark = '\n\n#endif  // RADIUS_HAVE_VEC（v722 新臂）'
assert t.count(mark) == 1, 'c6 endif anchor'
t = t.replace(mark, '\n' + c6blk + '#endif  // RADIUS_HAVE_VEC（v722 新臂）')

c6call = ('    if constexpr (!SMALL_US) {\n'
          '        // [v1960 · 本包唯一新增] c6 专用臂（本核查询区间局部格 + 全点 UB 驻留）。\n'
          '        //   与上面按扫描代价定价的那条**并列**、互不影响：它对 c6（`n <= 8192`）判负，本臂正是为那一档新开的。\n'
          '        //   门内自带 `D==2 ∧ !fp16 ∧ !seg ∧ n∈[1024,8192] ∧ k∈[1,32] ∧ k%8!=0 ∧ ignSame==0` 全套 fail-closed。\n'
          '        if (RadiusQueryCellsLocal<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
          '    }\n')
armend = ('        if (a.bx == 1 && a.by == 1 && armWorth &&\n'
          '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
          '    }\n')
t = sub1(t, armend, armend + c6call, 'c6-call')

# ---------------------------------------------------------------- merge 3: v1963 us4 anyk
i0 = v63.index('// ===== [v1791 · 全新 µs 独立极简小核 / v1930 改写逐查询循环 / v1952 单 GatherMask] =====')
i1 = v63.index('#endif  // RADIUS_HAVE_VEC', i0)
usblk = v63[i0:i1]
b0 = t.index('// ===== [v1791 · 全新 µs 独立极简小核 / v1930 改写逐查询循环] RadiusSmallDirect<DD, FP16> =====')
b1 = t.index('#endif  // RADIUS_HAVE_VEC', b0)
t = t[:b0] + usblk + t[b1:]

# ---------------------------------------------------------------- merge 4B: v1931 hidden fp16 seg arm
i0 = v50.index('// [v940] 多批逐批旋转后喂稠密臂')
i1 = v50.index('#endif  // RADIUS_HAVE_VEC', i0)
segblk = v50[i0:i1]
j0 = t.index('// [v940] 多批逐批旋转后喂稠密臂')
j1 = t.index('#endif  // RADIUS_HAVE_VEC', j0)
t = t[:j0] + segblk + t[j1:]

i0 = v50.index('    // [v1950 · 合入 B] 去掉 `!FP16`')
i1 = v50.index('    if (!FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {', i0)
segcall = v50[i0:i1]
oldcall = ('    if (!FP16 && a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {\n'
           '        if (RadiusRunSegVecF32<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
           '    }\n')
t = sub1(t, oldcall, segcall, 'segvec-call')

# ---------------------------------------------------------------- merge 4A: v1933 SMALL_US 直通入口
i0 = v50.index('    // ================= [v1950 · 合入 A = v1933 的 SMALL_US 直通入口')
entry_new = v50[i0:]
j0 = t.index('    RadiusTilingData tiling_data;')
t = t[:j0] + entry_new
assert t.endswith('}\n'), 'tail'

# ================================================================ v1965 真机 64 / 32 B 对齐修正（c6 臂）
# (a) 入口：a.x 的 32 B 对齐 fail-closed（点平面 DMA 源）
old = '        if (!(a.r > 0.0f) || !(a.r2 > 0.0f) || !(a.r2 <= 3.402823466e38f)) { return false; }\n'
new = old + (
    '        // [v1965 · 真机 32 B 对齐] `DataCopy(stg, gx[off*2], nfp)` 的 GM 源必须 32 B 对齐，\n'
    '        //   `off` 恒为 `kCh = 2048` 的倍数（`off*2*4` 是 16384 B 的倍数）⇒ 等价于 `a.x` 本身 32 B 对齐。\n'
    '        //   不满足就 fail-closed 交回旧路，绝不赌 `ACL 507015`（本臂是"新开的一条平行臂"，\n'
    '        //   退回旧路只是不赚，不是输）。\n'
    '        if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }\n')
t = sub1(t, old, new, 'c6-xalign')

# (b) 点平面补齐 8 -> 64：`CompareScalar` 的 calCount 必须是 64 的倍数
old = ('        const uint32_t nvu  = ((uint32_t)n + 7u) & ~7u;    // 点平面补齐到 8（毒化尾部最多 7 lane）\n'
       '        const uint32_t calP = (nvu + 31u) & ~31u;          // 掩码覆盖的 lane 数（32 的倍数）\n')
new = ('        // [v1965 · 真机 64 对齐] `CompareScalar` 的 `calCount` 必须是 **64 的倍数**（否则 `ACL 507035`）。\n'
       '        //   点平面补齐从 8 改成 **64**：门已限 `n <= kPt = 8192` ⇒ `nvu <= 8192`；尾部 `[n, nvu)` 由下面\n'
       '        //   x 装载循环的 `Duplicate(stg[nfp], GRID_FAR, ...)` 恒毒化为 GRID_FAR ⇒ 盒过滤每一块 `len`\n'
       '        //   恒为 64 的倍数（`ch0` 是 `kCh = 2048` 的倍数）⇒ `CompareScalar(..., len)` 直接合法。\n'
       '        const uint32_t nvu  = ((uint32_t)n + 63u) & ~63u;\n'
       '        const uint32_t calP = nvu;                         // nvu 已是 64 的倍数 ⇒ 掩码覆盖恰好 nvu lane\n')
t = sub1(t, old, new, 'c6-nvu')

# (c) 查询 y 的 DMA：源 `&gy[qb*2]` 32 B 对齐时走 DataCopy，否则逐查询标量装载（等价，100% 不炸 507015）
old = ('                const uint32_t capy = nqr * 2u;\n'
       '                uint32_t nfy = ((uint32_t)nqb * 2u + 7u) & ~7u;\n'
       '                if (nfy > capy) { nfy = capy; }\n'
       '                DataCopy(stg, gy[qb * 2], nfy);\n'
       '                if (capy > nfy) { Duplicate(stg[nfy], GRID_FAR, capy - nfy); }\n'
       '                SetFlag<HardEvent::MTE2_V>(0);\n'
       '                WaitFlag<HardEvent::MTE2_V>(0);\n'
       '                Gather(y0v, stg, ixcU, 0u, nqr);\n'
       '                Gather(y1v, stg, ixcU, 4u, nqr);\n'
       '                PipeBarrier<PIPE_V>();\n'
       '                SetFlag<HardEvent::V_MTE2>(0);\n'
       '                WaitFlag<HardEvent::V_MTE2>(0);\n')
new = ('                const uint32_t capy = nqr * 2u;\n'
       '                // [v1965 · 真机 32 B 对齐] `DataCopy` 的 GM 源地址 = `a.y + qb*8` 字节\n'
       '                //   ⇒ 需要 `a.y` 32 B 对齐 **且** `qb % 4 == 0`。不满足就改走**等价**的逐查询标量装载\n'
       '                //   （`RadiusLoadPoint<2,false>` 与 DMA 解交错**逐位同值**，同一个解码函数）⇒ 100% 杜绝 507015。\n'
       '                //   `nqb <= kQm = 2048` ⇒ 兜底只在极小 `m` / 奇数 `qb` 的形状上真跑，常规判题形状走 DMA 支。\n'
       '                const bool dmaYOk = ((reinterpret_cast<uint64_t>(a.y) & 31u) == 0u) && ((qb & 3) == 0);\n'
       '                if (dmaYOk) {\n'
       '                    uint32_t nfy = ((uint32_t)nqb * 2u + 7u) & ~7u;\n'
       '                    if (nfy > capy) { nfy = capy; }\n'
       '                    DataCopy(stg, gy[qb * 2], nfy);\n'
       '                    if (capy > nfy) { Duplicate(stg[nfy], GRID_FAR, capy - nfy); }\n'
       '                    SetFlag<HardEvent::MTE2_V>(0);\n'
       '                    WaitFlag<HardEvent::MTE2_V>(0);\n'
       '                    Gather(y0v, stg, ixcU, 0u, nqr);\n'
       '                    Gather(y1v, stg, ixcU, 4u, nqr);\n'
       '                    PipeBarrier<PIPE_V>();\n'
       '                    SetFlag<HardEvent::V_MTE2>(0);\n'
       '                    WaitFlag<HardEvent::V_MTE2>(0);\n'
       '                } else {\n'
       '                    for (int32_t q = 0; q < (int32_t)nqb; ++q) {\n'
       '                        float p0v, p1v, p2v;\n'
       '                        RadiusLoadPoint<2, false>(a.y, qb + (int64_t)q, p0v, p1v, p2v);\n'
       '                        y0v.SetValue((uint32_t)q, p0v);\n'
       '                        y1v.SetValue((uint32_t)q, p1v);\n'
       '                    }\n'
       '                    // 尾部 `[nqb, nqr)` 毒化：与 DMA 支的 `Duplicate(stg[nfy], GRID_FAR, ...)` 同义\n'
       '                    //   （`nqr` 是 8 的倍数 ⇒ 这次 Duplicate 的 32 B 写粒度合法）。\n'
       '                    for (uint32_t q = (uint32_t)nqb; q < nqr; ++q) {\n'
       '                        y0v.SetValue(q, GRID_FAR);\n'
       '                        y1v.SetValue(q, GRID_FAR);\n'
       '                    }\n'
       '                    // 与 DMA 支的 MTE2_V / V_MTE2 两条事件等价：这里只有 V 写 V 读 ⇒ 一条 V 屏障足够。\n'
       '                    PipeBarrier<PIPE_V>();\n'
       '                    PipeBarrier<PIPE_ALL>();\n'
       '                }\n')
t = sub1(t, old, new, 'c6-yalign')

# (d) 4c：向量算术 calCount `(uint32_t)nqb` -> `nqr`（32 B 对齐）；分格 CompareScalar 用 `nq64`（64 对齐）
i0 = t.index('            const uint32_t nqr = ((uint32_t)nqb + 7u) & ~7u;\n')
i1 = t.index('\n', i0) + 1
t = t[:i1] + ('            // [v1965 · 真机 64 对齐] `CompareScalar` 的 `calCount` 必须是 64 的倍数（第 5 步分格用）。\n'
              '            //   `oMASK` 有 1024 B = 8192 bit ⇒ `kQm = 2048` 在这里 64 对齐绰绰有余（8 倍余量）。\n'
              '            const uint32_t nq64 = ((uint32_t)nqb + 63u) & ~63u;\n') + t[i1:]

r0 = t.index('            // 4c. 分格')
r1 = t.index('            Add(qcl, dst, trm, (uint32_t)nqb);\n', r0) + len('            Add(qcl, dst, trm, (uint32_t)nqb);\n')
reg = t[r0:r1]
assert reg.count('(uint32_t)nqb') == 18, '4c count=%d' % reg.count('(uint32_t)nqb')
t = t[:r0] + reg.replace('(uint32_t)nqb', 'nqr') + t[r1:]

t = sub1(t, '                CompareScalar(mask, qcl, (float)(int32_t)cell, CMPMODE::EQ, (uint32_t)nqb);\n',
         '                CompareScalar(mask, qcl, (float)(int32_t)cell, CMPMODE::EQ, nq64);\n', 'c6-cmpcell')

# (e) 5d 精确复核：`al64`（64 对齐，同时是 32 B 的倍数）/ `kk8`（Duplicate 的 32 B 写粒度）
old5 = ('                const uint32_t ali = ((uint32_t)cnt + 7u) & ~7u;   // cnt ≤ 1024 = 容量\n'
        '                // 5d. 逐查询精确复核 + 逐槽写回（升序 ⇒ first-K 与扫描序逐槽一致）\n'
        '                for (int32_t tq = 0; tq < nqc; ++tq) {\n'
        '                    const int32_t qlv = ql.GetValue((uint32_t)tq);\n'
        '                    const int64_t qi  = qb + (int64_t)qlv;\n'
        '                    const int64_t st0 = qi * kk;\n'
        '                    if (cnt > 0) {\n'
        '                        const float vy0 = y0v.GetValue((uint32_t)qlv);\n'
        '                        const float vy1 = y1v.GetValue((uint32_t)qlv);\n'
        '                        Adds(dst, p0f, -vy0, ali);\n'
        '                        PipeBarrier<PIPE_V>();\n'
        '                        Mul(dst, dst, dst, ali);\n'
        '                        PipeBarrier<PIPE_V>();\n'
        '                        Adds(trm, p1f, -vy1, ali);\n'
        '                        PipeBarrier<PIPE_V>();\n'
        '                        Mul(trm, trm, trm, ali);\n'
        '                        PipeBarrier<PIPE_V>();\n'
        '                        Add(dst, dst, trm, ali);\n'
        '                        PipeBarrier<PIPE_V>();\n'
        '                        // calCount = cnt（不是 ali）⇒ 掩码位 [cnt, 32·⌈cnt/32⌉) 被清零，尾部无需毒化\n'
        '                        CompareScalar(mask, dst, a.r2, CMPMODE::LE, (uint32_t)cnt);\n'
        '                        PipeBarrier<PIPE_V>();\n'
        '                        Duplicate(t0, (int32_t)-1, (uint32_t)kki);\n'
        '                        Duplicate(t1, (int32_t)-1, (uint32_t)kki);\n'
        '                        Duplicate(qs, (int32_t)qi, (uint32_t)cnt);\n')
new5 = ('                // [v1965 · 真机 64 / 32 B 对齐] `cnt <= kPack = 1024` ⇒ `al64 <= 1024` 绝不越界。\n'
        '                //   ① `CompareScalar` 的 `calCount` 必须是 64 的倍数（否则 `ACL 507035`）；\n'
        '                //   ② 向量写的 calCount 另需 32 B 对齐（8 lane 的倍数）⇒ `al64` 同时满足 ①②；\n'
        '                //   ③ `Duplicate` 只有 32 B 写粒度约束 ⇒ `kk8`（`t0/t1` 容量 1024 ≫ 32）；\n'
        '                //   ④ `GatherMask` 仍传**真实 `cnt`** ⇒ 掩码位 `[cnt, al64)` 的垃圾绝不进结果。\n'
        '                const uint32_t al64 = ((uint32_t)cnt + 63u) & ~63u;\n'
        '                const uint32_t kk8  = ((uint32_t)kki + 7u) & ~7u;\n'
        '                // 5d. 逐查询精确复核 + 逐槽写回（升序 ⇒ first-K 与扫描序逐槽一致）\n'
        '                for (int32_t tq = 0; tq < nqc; ++tq) {\n'
        '                    const int32_t qlv = ql.GetValue((uint32_t)tq);\n'
        '                    const int64_t qi  = qb + (int64_t)qlv;\n'
        '                    const int64_t st0 = qi * kk;\n'
        '                    if (cnt > 0) {\n'
        '                        const float vy0 = y0v.GetValue((uint32_t)qlv);\n'
        '                        const float vy1 = y1v.GetValue((uint32_t)qlv);\n'
        '                        Adds(dst, p0f, -vy0, al64);\n'
        '                        PipeBarrier<PIPE_V>();\n'
        '                        Mul(dst, dst, dst, al64);\n'
        '                        PipeBarrier<PIPE_V>();\n'
        '                        Adds(trm, p1f, -vy1, al64);\n'
        '                        PipeBarrier<PIPE_V>();\n'
        '                        Mul(trm, trm, trm, al64);\n'
        '                        PipeBarrier<PIPE_V>();\n'
        '                        Add(dst, dst, trm, al64);\n'
        '                        PipeBarrier<PIPE_V>();\n'
        '                        // 掩码覆盖 `[0, al64)`（64 的倍数）；尾部垃圾 lane 由下面的真实 `cnt` 截断\n'
        '                        CompareScalar(mask, dst, a.r2, CMPMODE::LE, al64);\n'
        '                        PipeBarrier<PIPE_V>();\n'
        '                        Duplicate(t0, (int32_t)-1, kk8);\n'
        '                        Duplicate(t1, (int32_t)-1, kk8);\n'
        '                        Duplicate(qs, (int32_t)qi, al64);\n')
t = sub1(t, old5, new5, 'c6-5d')

# 落盘（UTF-8 + LF-only）
os.makedirs(os.path.join(OUT, 'op_kernel'), exist_ok=True)
os.makedirs(os.path.join(OUT, 'op_host'), exist_ok=True)
open(os.path.join(OUT, K), 'w', encoding='utf-8', newline='\n').write(t)
for rel in ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']:
    b = open(os.path.join(BASE, rel), 'rb').read()
    assert b'\r' not in b
    open(os.path.join(OUT, rel), 'wb').write(b)
print('written bytes', len(t.encode('utf-8')), 'lines', t.count('\n'))
print('CRLF', t.count('\r\n'), 'CR', t.count('\r'))
