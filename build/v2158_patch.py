# -*- coding: utf-8 -*-
"""v2158-us4-deep 生成器：从 `v2154-us4-turbo` 整目录复制 → 对内核做 6 处**定点**替换。

规则：只新建 `ops/radius/v2158-us4-deep/**`；`v2154` 与任何既有包**一个字节都不碰**。
读写全程**二进制**（utf-8 解码 → 替换 → 编码 → 写盘）⇒ 不会引入 CRLF（A6 红线）。

三刀（本次「深度优化」的定义，逐条见 NOTES.md §2）：
  深 1  `!segA`：压实暂存 `tmpi` 的步长由 `as` 改成 `kk8` ⇒ 一整批逐格连续
        ⇒ 预填 rem 条 `Duplicate` → **1 条**；发布 rem 条 `Adds` → **1 条**。
  深 2  `segA`：三区序发布从「逐槽 `o1i.SetValue`」→「**3 条向量 `Adds` + 1 条尾补 `Duplicate`**」
        （v2143 §3 的形态，但 32 B 落盘约束改为**结构性满足**：区段在前、尾补在后）。
  深 3  小项：`qvi` 的 `nq` 条 `Duplicate` → 1 条 `Duplicate` + `ceil(log2 nq)` 条倍长 `Adds`；
        `mkp`（`k%8!=0` 的写回掩码）在 `prowl <= 4` 时用 1 条 `Duplicate` 替掉
        `Duplicate + V_S + nq 次 SetValue + S_V`（两次流水线排干）；
        `py[scB+1]` 用寄存器锁存（每查询省一次 GM 标量读 ≈73 cycle）。

用法： python -B build\\v2158_patch.py
"""
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2154-us4-turbo')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2158-us4-deep')

FILES = [
    ('op_kernel/radius.cpp', True),
    ('op_kernel/radius_tiling.h', False),
    ('op_kernel/tiling_key_radius.h', False),
    ('op_host/radius.cpp', False),
]

# (tag, old, new)  —— 每条都必须**恰好命中 1 次**
PATCH = []

# ---------------------------------------------------------------------------
# 深 3a：`qvi` 全批一次 Duplicate + 倍长 Adds（nq 条 → 1 + ceil(log2 nq) 条）
# ---------------------------------------------------------------------------
PATCH.append((
    'qvi-doubling',
    """    for (int64_t q = 0; q < nq; ++q) {
        Duplicate(qvi[(uint32_t)(q * kk8)], (int32_t)(qs0 + q), (uint32_t)kk8);
    }
""",
    """    //   [v2158 · 深 3a] `nq` 条 `Duplicate` → `1 + ceil(log2 nq)` 条（倍长造 `qvi`）
    //   每一行的值 = `qs0 + 行号`，行宽 `kk8`（8 对齐）⇒ 与 `ixi32` 的倍长造表同式：
    //   `Adds(dst[q*m], src[0], m, m*kk8)` 把「前 m 行的值 +m」写进「第 m..2m 行」。
    Duplicate(qvi, (int32_t)qs0, (uint32_t)kk8);
    for (int64_t m2 = 1; m2 < nq; m2 <<= 1) {
        const int64_t cnt2 = ((nq - m2) < m2) ? (nq - m2) : m2;
        Adds(qvi[(uint32_t)(m2 * kk8)], qvi, (int32_t)m2, (int32_t)(cnt2 * kk8));
        PipeBarrier<PIPE_V>();
    }
"""))

# ---------------------------------------------------------------------------
# 深 3b：`k % 8 != 0` 的写回掩码 `mkp`——周期 ≤ 4 字节时整块一条 Duplicate
# ---------------------------------------------------------------------------
PATCH.append((
    'mkp-dup',
    """    if ((kk & 7) != 0) {
        Duplicate(mkpi, (int32_t)-1, 32u);
        SetFlag<HardEvent::V_S>(1);
        WaitFlag<HardEvent::V_S>(1);
        const uint32_t prowl  = (uint32_t)kk8 >> 3;                  // 每行掩码字节数
        const uint8_t  lastbl = (uint8_t)((1u << ((uint32_t)kk & 7u)) - 1u);
        for (uint32_t r = 0; r < (uint32_t)nq; ++r) {
            mkp.SetValue(r * prowl + prowl - 1u, lastbl);
        }
        SetFlag<HardEvent::S_V>(1);
        WaitFlag<HardEvent::S_V>(1);
    }
""",
    """    if ((kk & 7) != 0) {
        //   [v2158 · 深 3b] 掩码图案是**周期的**：每行 `prowl = kk8/8` 字节、只有末字节是 `lastbl`
        //   （低 `kk%8` 位置 1），其余 0xFF。`prowl ∈ {1,2,4}` 时 4 字节字内图案自重复 ⇒
        //   一个 int32 常量重复 32 次就是整块 128 B ⇒ **一条 `Duplicate`**，
        //   替掉旧形态的 `Duplicate + V_S + nq 次 SetValue + S_V`（**两次流水线排干**）。
        //   `prowl == 8` 需要 2 字交替，仍走旧形态（只在 `kk ∈ [57,64]` 出现，不在判题四格）。
        const uint32_t prowl  = (uint32_t)kk8 >> 3;                  // 每行掩码字节数
        const uint32_t lastbl = (1u << ((uint32_t)kk & 7u)) - 1u;    // 末字节（低 kk%8 位）
        if (prowl == 1u) {
            Duplicate(mkpi, (int32_t)(lastbl * 0x01010101u), 32u);
        } else if (prowl == 2u) {
            Duplicate(mkpi, (int32_t)((0xFFu | (lastbl << 8u)) * 0x00010001u), 32u);
        } else if (prowl == 4u) {
            Duplicate(mkpi, (int32_t)(0xFFFFFFu | (lastbl << 24u)), 32u);
        } else {
            Duplicate(mkpi, (int32_t)-1, 32u);
            SetFlag<HardEvent::V_S>(1);
            WaitFlag<HardEvent::V_S>(1);
            for (uint32_t r = 0; r < (uint32_t)nq; ++r) {
                mkp.SetValue(r * prowl + prowl - 1u, (uint8_t)lastbl);
            }
            SetFlag<HardEvent::S_V>(1);
            WaitFlag<HardEvent::S_V>(1);
        }
    }
"""))

# ---------------------------------------------------------------------------
# 深 2 准备：`d2` 的 int32 视图（`segA` 发布用，避免每处都写一长串 ReinterpretCast）
# ---------------------------------------------------------------------------
PATCH.append((
    'd2i-decl',
    """    LocalTensor<int32_t> fti (TPosition::VECCALC, oD2, NBB);   // [v2154] `Mins` 结果（0 / -1），与 `d2`/`ft` 复用
""",
    """    LocalTensor<int32_t> fti (TPosition::VECCALC, oD2, NBB);   // [v2154] `Mins` 结果（0 / -1），与 `d2`/`ft` 复用
    LocalTensor<int32_t> d2i (TPosition::VECCALC, oD2, NBB);   // [v2158 · 深 2] `d2` 的 int32 视图（`segA` 发布源）
"""))

# ---------------------------------------------------------------------------
# 深 3c：`py[scB+1]` 寄存器锁存
# ---------------------------------------------------------------------------
PATCH.append((
    'py-cache',
    """        scB = lo2;
    }
""",
    """        scB = lo2;
    }
    //   [v2158 · 深 3c] `py[scB+1]` 锁在寄存器里：`py` 是 **GM** 标量读（≈73 cycle/次），
    //   旧形态每个查询都要读一次它来判「要不要推进 y 批号」；本包只在推进时读。
    int64_t cPy1 = segA ? a.py[scB + 1] : 0;
"""))

# ---------------------------------------------------------------------------
# 深 1 + 深 2 主体：批内预填/压实/发布
# ---------------------------------------------------------------------------
PATCH.append((
    'prefill-gather-publish',
    """        for (int32_t t = 0; t < rem; ++t) {
            if (!batchMask) {
                PipeBarrier<PIPE_V>();
                CompareScalar(mk8, d2[t * asw], a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
            }
            if (!segA) {
                Duplicate(tmpi[t * asw], (int32_t)-1, kk8i);   // [v2154 · 刀 1] 空槽 = -1 = 0xFFFFFFFF
            } else {
                // [v2136] 三区序要重排，-1 的预填必须落在**发布行**上（`tmpf` 在这一支不用）
                // [v2154 · 刀 1] 发布行直接就是 `o1i` 的 int32 行（`cS` 整块退役）
                Duplicate(o1i[(uint32_t)((q0 + (int64_t)t) * kk8)], (int32_t)-1, kk8i);
            }
        }
        if (!segA) {
        PipeBarrier<PIPE_V>();                       // 预填 → GatherMask
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**
            GatherMask(tmpi[t * asw], ixi32, mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
        }
        PipeBarrier<PIPE_V>();                       // GatherMask → Adds
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            // [v2154 · 刀 1] int32 纯拷贝 ⇒ 直接发布成 `o1i` 行（命中 = j，空槽 = -1），**0 次 `Cast`**
            Adds(o1i[rowOff], tmpi[t * asw], (int32_t)0, kk8i);
        }
        if (q0 + (int64_t)Tb < qseg) {
            PipeBarrier<PIPE_V>();                   // [v2154 · 刀 4] 只有还有下一批时才要这道 WAR 屏障
        }
        } else {
""",
    """        for (int32_t t = 0; t < rem; ++t) {
            if (!batchMask) {
                PipeBarrier<PIPE_V>();
                CompareScalar(mk8, d2[t * asw], a.r2, CMPMODE::LE, al);
                PipeBarrier<PIPE_V>();
            }
        }
        if (!segA) {
        //   ===== [v2158 · 深 1] 压实暂存改成 **kk8 步长的紧凑行** ⇒ 预填 1 条、发布 1 条 =====
        //   旧（v2154）：每查询 `Duplicate(tmpi[t*asw],-1,kk8)` + `GatherMask(tmpi[t*asw])`
        //   + `Adds(o1i[rowOff], tmpi[t*asw], 0, kk8)` ⇒ 3*rem 条向量指令，其中 2*rem 条是纯搬运。
        //   关键事实：`tmpi` 只是**压实落点**，它的步长与距离缓冲 `d2` 的 `as` 步长**没有任何关系**
        //   （掩码按 `d2` 的行取 `mk8U[(t*asw)>>5]`，落点另算）⇒ 改按 `kk8` 落之后，
        //   一整批 `rem*kk8` 格在 UB 里逐格连续 ⇒ 预填与发布各自合并成 1 条，且 `o1i` 的
        //   `q0*kk8` 起也是连续段 ⇒ 发布就是 `tmpi[0, rem*kk8) → o1i[q0*kk8, …)` 的一整段拷贝。
        //   长度恒 8 对齐（`kk8 % 8 == 0`）、`o1i` 行基址 `q0*kk8` 亦 8 对齐 ⇒ 不碰 32 B 落盘红线。
        Duplicate(tmpi, (int32_t)-1, (uint32_t)(rem * kk8i));   // 空槽 = -1 = 0xFFFFFFFF
        PipeBarrier<PIPE_V>();                       // 预填 → GatherMask
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**
            GatherMask(tmpi[(uint32_t)(t * kk8i)], ixi32, mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
        }
        PipeBarrier<PIPE_V>();                       // GatherMask → Adds
        // 一整批一行 `Adds`：命中 = j，空槽 = -1，与 `o1i` 的 `rem` 行逐格一一对应
        Adds(o1i[(uint32_t)(q0 * kk8)], tmpi, (int32_t)0, (int32_t)(rem * kk8i));
        if (q0 + (int64_t)Tb < qseg) {
            PipeBarrier<PIPE_V>();                   // WAR：下一批的 `Duplicate` 覆写 `tmpi`
        }
        } else {
"""))

# ---------------------------------------------------------------------------
# 深 2：`segA` 三区序发布
# ---------------------------------------------------------------------------
PATCH.append((
    'segA-publish',
    """            int64_t nSl = 0;
            if (xbe > xb) {                          // 三区序（golden 的 probe 支）
                const int64_t cW = nAC - nA;         // c = 窗内命中数
                const int64_t ch = (cW < kk) ? cW : kk;
                for (int64_t s = 0; s < ch; ++s) {   // head = F[0, min(c,K))
                    o1i.SetValue(rowOff + (uint32_t)nSl, d2.ReinterpretCast<int32_t>().GetValue(base + (uint32_t)s));
                    ++nSl;
                }
            }
            // tail：窗内从第 nAC 个（= xbe 之后）起；空窗（`xbe <= xb`，v313 不成立）从第 nA 个（= xb）起环绕
            int64_t s = (xbe > xb) ? nAC : nA;
            while (s < H && nSl < kk) {
                o1i.SetValue(rowOff + (uint32_t)nSl, d2.ReinterpretCast<int32_t>().GetValue(base + (uint32_t)s));
                ++s;
                ++nSl;
            }
            s = 0;
            while (s < nA && nSl < kk) {             // tail 第二段 = [0, xb) 升序 = F[0, nA)
                o1i.SetValue(rowOff + (uint32_t)nSl, d2.ReinterpretCast<int32_t>().GetValue(base + (uint32_t)s));
                ++s;
                ++nSl;
            }
        }
""",
    """            //   ===== [v2158 · 深 2] 发布：逐槽标量写 ⇒ 3 条向量拷贝 + 1 条尾补 =====
            //   旧（v2154）：三个区段**逐槽** `o1i.SetValue(...)`，每查询最多 `K` 次 UB 标量写
            //   （`K <= 64`，每次 7.4 cycle，且源端还要一条 `d2.GetValue`）⇒ `segA` 的标量时间
            //   就是被这一段吃掉的（c2 的 `scalar_time` 在 v2154 上 +3%~+6% 的**唯一**可疑来源）。
            //   新：三个区段在 `d2`（已升序的命中链）里都是**连续区间** ⇒ 三条 `Adds<int32_t>(…,0,…)`
            //   整段搬运；行尾 `[ch+nb+nc, kk8)` 再补一条 `Duplicate(-1)`。
            //   ⇒ 行内容被「三个区段 + 尾补」**完全确定**，不再需要事先铺 `-1` 的预填
            //   （所以 `segA` 支本轮连预填那一条 `Duplicate` 也省了）。
            //   ⚠️ 顺序是「区段在前、尾补在后」：即使某条向量写按 32 B 粒度过界（AGENTS §4.1），
            //   落在**本行行尾**的脏值也一定被后面那条 `Duplicate` 覆盖；落在下一行行首的脏值
            //   则由下一行自己的「区段 + 尾补」覆盖 —— 32 B 约束在这里是**结构性满足**，
            //   不依赖"向量写不越界"这个假设（比 v2143 §3 的原方案更保守）。
            int64_t ch = 0;
            if (xbe > xb) {                          // 三区序（golden 的 probe 支）
                const int64_t cW = nAC - nA;         // c = 窗内命中数
                ch = (cW < kk) ? cW : kk;            // head = F[0, min(c,K))
            }
            // tail：窗内从第 nAC 个（= xbe 之后）起；空窗（`xbe <= xb`，v313 不成立）从第 nA 个（= xb）起环绕
            const int64_t s0 = (xbe > xb) ? nAC : nA;
            int64_t nb = H - s0;
            if (nb < 0) { nb = 0; }
            if (nb > (kk - ch)) { nb = kk - ch; }
            int64_t nc = nA;                         // tail 第二段 = [0, xb) 升序 = F[0, nA)
            if (nc > (kk - ch - nb)) { nc = kk - ch - nb; }
            if (ch > 0) {
                Adds(o1i[rowOff], d2i[base], (int32_t)0, (int32_t)ch);
            }
            if (nb > 0) {
                Adds(o1i[rowOff + (uint32_t)ch], d2i[base + (uint32_t)s0], (int32_t)0, (int32_t)nb);
            }
            if (nc > 0) {
                Adds(o1i[rowOff + (uint32_t)(ch + nb)], d2i[base], (int32_t)0, (int32_t)nc);
            }
            const int64_t tot2 = ch + nb + nc;
            if (tot2 < kk8) {
                Duplicate(o1i[rowOff + (uint32_t)tot2], (int32_t)-1, (uint32_t)(kk8 - tot2));
            }
        }
"""))

# ---------------------------------------------------------------------------
# 深 3c（使用侧）：`while` 判据改用寄存器副本
# ---------------------------------------------------------------------------
PATCH.append((
    'py-use',
    """            while ((scB + 1) < a.by && a.py[scB + 1] <= qi) { ++scB; }   // 与标量支 L3263 同式
            if (scB >= a.bx) { scB = a.bx - 1; }     // 与标量支 L3276 同式（host 已保证 bx >= 1）
""",
    """            while ((scB + 1) < a.by && cPy1 <= qi) { ++scB; cPy1 = a.py[scB + 1]; }   // 与标量支同式
            if (scB >= a.bx) { scB = a.bx - 1; cPy1 = a.py[scB + 1]; }   // 同标量支 L3276（host 保证 bx >= 1）
"""))


def main():
    if os.path.exists(DST):
        raise SystemExit('目标目录已存在，不覆盖：%s' % DST)
    for rel, _ in FILES:
        s = os.path.join(SRC, rel.replace('/', os.sep))
        if not os.path.isfile(s):
            raise SystemExit('缺源文件：%s' % s)
    os.makedirs(os.path.join(DST, 'op_kernel'), exist_ok=True)
    os.makedirs(os.path.join(DST, 'op_host'), exist_ok=True)
    for rel, _ in FILES:
        s = os.path.join(SRC, rel.replace('/', os.sep))
        d = os.path.join(DST, rel.replace('/', os.sep))
        shutil.copyfile(s, d)
        print('  copy %-32s %7d B' % (rel, os.path.getsize(d)))

    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    txt = io.open(kp, 'rb').read().decode('utf-8')
    for tag, old, new in PATCH:
        got = txt.count(old)
        if got != 1:
            raise SystemExit('[%s] 锚点命中 %d 次（应为 1）' % (tag, got))
        txt = txt.replace(old, new, 1)
        print('  patch %-28s ok  (+%d B)' % (tag, len(new.encode('utf-8')) - len(old.encode('utf-8'))))
    out = txt.encode('utf-8')
    if b'\r' in out:
        raise SystemExit('产物含 CR (0x0D)')
    io.open(kp, 'wb').write(out)
    print('  write op_kernel/radius.cpp        %7d B' % len(out))
    tot = 0
    for rel, _ in FILES:
        tot += os.path.getsize(os.path.join(DST, rel.replace('/', os.sep)))
    print('')
    print('RESULT: 4 个上传文件合计 %d B（红线 390000）%s' % (tot, 'OK' if tot < 390000 else 'FAIL'))
    return 0 if tot < 390000 else 1


sys.exit(main())
