# -*- coding: utf-8 -*-
"""v1604-wslot2 -> v1607-rowvec：c6 命中落槽 逐命中标量 -> 整段向量写（v1231-idrow Change D 形态）"""
import hashlib, io, os, shutil

ROOT = r"D:\cann_gcc_2026_mfg"
SRCD = os.path.join(ROOT, r"ops\radius\v1604-wslot2")
DSTD = os.path.join(ROOT, r"ops\radius\v1607-rowvec")
S = os.path.join(SRCD, r"op_kernel\radius.cpp")
D = os.path.join(DSTD, r"op_kernel\radius.cpp")
md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest().upper()
assert DSTD.startswith(ROOT + r"\ops\radius\v1607-rowvec")
shutil.copytree(SRCD, DSTD, dirs_exist_ok=True)
t = io.open(D, 'r', encoding='utf-8', newline='').read()
assert '\r' not in t
n0 = t.count('\n')

def once(old, new, tag):
    global t
    c = t.count(old)
    assert c == 1, "%s 锚点命中 %d 次（应为 1）" % (tag, c)
    t = t.replace(old, new)

# ---- E1: rowPre（静态部分）----
A1 = '    const bool segGate = (nslotMax1604 > (int64_t)WSLOT);'
E1 = A1 + '''
    // ===== [v1607 · 唯一变量 · 半静态门] 行向量写（`v1231-idrow` Change D 形态）=====
    //   为什么必须一起判：`sel` 的来源表在这一炮里从「字节偏移表 ix」换成「恒等表 ixs」
    //   （只对本门为真的格子换）⇒ 本门必须**先于** GatherMask 决定，且必须与写端同一个布尔，
    //   否则"表换了、写端却按旧语义除以 DD*4"会写错点。
    //   `DD*4 == 8`（只 D=2）：恒等表下 `sel[r] = hit`，不需要任何除法；D=3 的 `DD*4 = 12`
    //   不是 2 的幂，本仓 int32 向量算术只剩 `Adds` 可用（`Muls<int32>` v365 RE、int↔float Cast v371 RE、
    //   `CreateVecIndex`+`Muls<int32>` v640 RE）⇒ 12 无法在向量上精确除掉 ⇒ **D=3 不进本门**。
    //   `a.k % 8 == 0`：8 槽粒度的 C-a 条件（kk = a.k，L955 无钳位）。
    const bool rowPre = (nslotMax1604 > (int64_t)4096) && (nslotMax1604 <= (int64_t)WSLOT)
                        && (!a.seg) && (!a.ignSame) && (!segGate)
                        && (a.k > 0) && (a.k <= 256) && (a.k % 8 == 0) && (DD * 4 == 8);'''
once(A1, E1, 'E1 segGate')

# ---- E2: 恒等表（建进 v427 起一直空着的 oIX 槽）----
A2 = '''        if (e < ntab) { ix.SetValue(e, e * st); }
    }
#endif
'''
E2 = A2 + '''
    // ===== [v1607] 恒等表 `ixs`：写进 `oIX` 槽（v427 删表后该槽一直空着、**NB*4 B 一直占着**）=====
    //   为什么不能省：向量写要 `nbase + hit`，而 `ix[r] = hit*(DD*4)`；向量上除不掉 `DD*4`（见 E1 注释）。
    //   代价：`ntab/2` 次 64 位标量 SetValue，**每核一次**（不在分块循环里）⇒ c6 上 ntab=512 ⇒ 256 次/核，
    //   摊到 1301 条查询 ≈ 0.2 cycle/查询；换掉的是每查询 16 次 `sel` 标量读（118.4 cycle）⇒ 比值 1:600。
    //   ⚠️ 这是"把 v355/v427 删掉的第二张表按需装回来"，不是"造表向量化"（那条 4/4 RE，已闭）。
    if (rowPre) {
        LocalTensor<int32_t> ixs(TPosition::VECCALC, (uint32_t)oIX, (uint32_t)NB);
        auto ix64s = ixs.ReinterpretCast<int64_t>();
        uint32_t j = 0;
        for (; j + 1u < ntab; j += 2u) {
            const uint64_t lo = (uint64_t)j;
            const uint64_t hi = (uint64_t)(j + 1u);
            ix64s.SetValue(j >> 1, (int64_t)((hi << 32) | lo));
        }
        if (j < ntab) { ixs.SetValue(j, (int32_t)j); }
    }
'''
once(A2, E2, 'E2 造表')

# ---- E3: rowOK（运行期门）----
A3 = '            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----'
E3 = '''            // [v1607] 行向量写门 = 静态 `rowPre` ∧ 攒批真开（`bs`/`sk.burst`）+ 表够长。
            //   规格 §6 的运行期项 `nhx >= 16` 只许加在写点里（`nh` 是 GatherMask 出参，此处还不存在）。
            const bool rowOK = rowPre && bs && sk.burst && (ntab >= 8u);
''' + A3
once(A3, E3, 'E3 逐查询')

# ---- E4: GatherMask 的 src0 按 rowPre 换表 ----
A4 = '                    GatherMask(sel, ix.ReinterpretCast<int32_t>(), mk8.ReinterpretCast<uint32_t>(), true, nvu,'
E4 = '''                    // [v1607] rowPre 真 ⇒ src0 = 恒等表 `ixs`（`sel[r] = hit`，写端无需除法）；否则 = 字节偏移表
                    LocalTensor<int32_t> gsrc = rowPre ? ixs_g : ix.ReinterpretCast<int32_t>();
                    GatherMask(sel, gsrc, mk8.ReinterpretCast<uint32_t>(), true, nvu,'''
once(A4, E4, 'E4 GatherMask')

# ---- E5: 非 ignSame 分支 = rowOK 向量写 + 回退 ----
A5 = '''                    } else {
                        int64_t r = 0;
                        for (; r + 1 < nh && cntq + 1 < kk; r += 2) {
                            const int64_t pr = sel2.GetValue((uint32_t)(r >> 1));
                            int64_t g = nbase + (int64_t)((int32_t)((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL)) / (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;
                            g = nbase + (int64_t)((int32_t)((uint32_t)(((uint64_t)pr) >> 32)) / (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;
                        }
                        for (; r < nh && cntq < kk; ++r) {
                            const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
                        }
                    }'''
E5 = '''                    } else if (rowPre) {
                        // ===== [v1607 · 唯一变量] 整段向量写（形态逐字取自 v1231-idrow L1369–1416）=====
                        //   本分支里 `sel[r]` 已是**块内下标**（E4 换了表）⇒ `g = nbase + sel[r]`。
                        //   契约 C1（只点选择）：本段只用 {Adds, Cast, Duplicate}，**无** Sort32/MrgSort/
                        //     permute Gather/Brcb ⇒ 输出顺序 = 扫描序（LSB-first，v653 已证）。
                        //   契约 C2（单调前缀）：写索引 `t = qrow + cntq`（与 `RadiusPut2` 的 slot 实参**同一表达式**；
                        //     v1231 原文写的是 `q*kk`，只在 qbase==0 时与 qrow 相等 ⇒ 这里**改用 qrow**，
                        //     见 NOTES.md §10.3 的偏离说明）。只覆盖 `[cntq, cntq+m4)` 这一段连续前缀。
                        //   契约 C3（对齐只许前导填充）：头段最多 7 个命中走标量，**绝不把尾巴前移**。
                        const int64_t nhx = (nh < (kk - cntq)) ? nh : (kk - cntq);
                        if (nhx > 0) {
                            if (nhx >= 16) {
                                // (1) g[r] = nbase + sel[r] —— 独立量 `gall`（照抄 v1231 的 `oG` 形态；
                                //     这里复用 `d2` 区：`CompareScalar` 之后 d2 已死，且 sel 在 oTT 不交叠）
                                LocalTensor<int32_t> gall(TPosition::VECCALC, (uint32_t)oD2, 256u);
                                Adds(gall, sel, (int32_t)nbase, (int32_t)nhx);
                                // V(Adds) 写完 → 下面头/尾段标量读 gall（V→S）⇒ 必须全屏障
                                PipeBarrier<PIPE_ALL>();
                                // (2) 头段 ≤7 槽标量补齐（c6: cntq=0 ⇒ hd=0 ⇒ 一次都不跑）
                                const int64_t hd = (int64_t)((8 - (cntq & 7)) & 7);
                                const int64_t h1 = (hd < nhx) ? hd : nhx;
                                for (int64_t r = 0; r < h1; ++r) {
                                    RadiusPut2(sk, a, qrow + cntq, qi, (int64_t)gall.GetValue((uint32_t)r), a0, b0, a1, b1);
                                    ++cntq;
                                }
                                // (3) 主体：8 槽一组
                                //     源 `gall[done]`：done%8==0 ⇒ done*4 % 32 == 0 ✓
                                //     落点 `t = qrow + cntq`：kk=16 ⇒ qrow%8==0，cntq 刚顶到 8 的倍数 ⇒ t%8==0
                                //     ⇒ t*8 % 64 == 0（比 32 B 要求强一倍）✓
                                int64_t done = h1;
                                const int64_t m4 = ((nhx - done) / 8) * 8;
                                if (m4 > 0) {
                                    const uint32_t t = (uint32_t)(qrow + cntq);
                                    LocalTensor<int32_t> qi32(TPosition::VECCALC, (uint32_t)(oD2 + 1024u), 256u);
                                    Cast(sk.u1[t], gall[(uint32_t)done], RoundMode::CAST_NONE, (int32_t)m4);
                                    Duplicate(qi32, (int32_t)qi, (int32_t)m4);
                                    PipeBarrier<PIPE_V>();
                                    Cast(sk.u0[t], qi32, RoundMode::CAST_NONE, (int32_t)m4);
                                    PipeBarrier<PIPE_V>();
                                    cntq += m4; done += m4;
                                }
                                // (4) 尾段 ≤7 槽标量
                                for (; done < nhx; ++done) {
                                    RadiusPut2(sk, a, qrow + cntq, qi, (int64_t)gall.GetValue((uint32_t)done), a0, b0, a1, b1);
                                    ++cntq;
                                }
                            } else {
                                // 运行期门不过（nhx < 16）：本分支 `sel` 已是块内下标 ⇒ **不除**
                                for (int64_t r = 0; r < nhx; ++r) {
                                    RadiusPut2(sk, a, qrow + cntq, qi,
                                                nbase + (int64_t)sel.GetValue((uint32_t)r), a0, b0, a1, b1);
                                    ++cntq;
                                }
                            }
                        }
                    } else {
                        // ---- 以下 = 父包 v1604 老路，逐字不动（缩进保持原样，便于逐行 diff）----
                        int64_t r = 0;
                        for (; r + 1 < nh && cntq + 1 < kk; r += 2) {
                            const int64_t pr = sel2.GetValue((uint32_t)(r >> 1));
                            int64_t g = nbase + (int64_t)((int32_t)((uint32_t)((uint64_t)pr & 0xFFFFFFFFULL)) / (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;
                            g = nbase + (int64_t)((int32_t)((uint32_t)(((uint64_t)pr) >> 32)) / (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1); ++cntq;
                        }
                        for (; r < nh && cntq < kk; ++r) {
                            const int64_t g = nbase + (int64_t)(sel.GetValue((uint32_t)r) / (int32_t)(DD * 4));
                            RadiusPut2(sk, a, qrow + cntq, qi, g, a0, b0, a1, b1);
                            ++cntq;
                        }
                    }'''
# 注：E5 的 `} else if (rowPre) {` 之后已经没有 ignSame 分支的问题——
#     rowPre 里含 (!a.ignSame)，且这个 else 分支本身就是 a.ignSame 的 else ⇒ 语义闭合。
once(A5, E5, 'E5 写点')

# E4 里用了 ixs_g：在 E2 之外再给一个**无条件**可见的别名（供 GatherMask 的 src0 用）
A6 = '    if (rowPre) {\n        LocalTensor<int32_t> ixs(TPosition::VECCALC, (uint32_t)oIX, (uint32_t)NB);'
E6 = ('    LocalTensor<int32_t> ixs_g(TPosition::VECCALC, (uint32_t)oIX, (uint32_t)NB);\n'
      '    if (rowPre) {\n        LocalTensor<int32_t> ixs = ixs_g;')
once(A6, E6, 'E6 ixs_g')

assert '\r' not in t
for k in ['rowPre', 'rowOK', 'ixs_g', 'Adds(gall, sel', 'Cast(sk.u1[t], gall[(uint32_t)done]']:
    assert t.count(k) >= 1, k
ban = [l for l in t.split('\n') if ('Sort32' in l or 'MrgSort' in l or 'Brcb' in l) and '//' not in l]
assert ban == [], ban   # C1：禁用的 API 只许出现在注释里
io.open(D, 'w', encoding='utf-8', newline='\n').write(t)
print("LINES %d -> %d (%+d)" % (n0, t.count('\n'), t.count('\n') - n0))
print("MD5 parent = %s" % md5(S))
print("MD5 v1607  = %s   %d B   CRLF=%d" % (md5(D), os.path.getsize(D), io.open(D, 'rb').read().count(b'\r\n')))
print("RESULT: PATCH OK")
