# -*- coding: utf-8 -*-
"""v2263-us4-d3gm 生成器：base = v2221-s4pack-c4dma，唯一变量 = D=3 解交错改走三周期掩码 GatherMask。

为什么不是 v2262：lead 下令两包各自以干净 v2221 为基（v2262 = 分块扫描，v2263 = D=3 掩码），
两包互不叠加 ⇒ 各自都是单变量、可独立 A/B。

用法：python -B build/v2263_us4_d3gm_make.py
"""
import hashlib
import io
import os
import sys

BASE = 'ops/radius/v2221-s4pack-c4dma'
OUT = 'ops/radius/v2263-us4-d3gm'
SRC_KERNEL_MD5 = '17eafcaff0625e77a16e9996beed97f9'   # v2221 的 op_kernel/radius.cpp
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def replace_once(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        raise SystemExit('[FATAL] %s：期望 1 处，实际 %d 处\n---\n%s\n---' % (tag, n, old))
    return text.replace(old, new, 1)


def main():
    kb = os.path.join(BASE, 'op_kernel', 'radius.cpp')
    raw = io.open(kb, 'rb').read()
    md5 = hashlib.md5(raw).hexdigest()
    if md5 != SRC_KERNEL_MD5:
        raise SystemExit('[FATAL] 父包 kernel md5 不符：%s != %s' % (md5, SRC_KERNEL_MD5))
    t = raw.decode('utf-8')
    cr0 = t.count('\r')
    n_gather0 = t.count('Gather(')
    n_gm0 = t.count('GatherMask(')

    # ------------------------------------------------------------------ P1
    # 删 `ix`(uint32 字节偏移表) / `ixs`(int32 倍长源)，改成三条三周期掩码的落点（复用 oIX，零新增 UB）
    old1 = (
        "    LocalTensor<uint32_t> ix   (TPosition::VECCALC, oIX,   NB);\n"
        "    LocalTensor<int32_t>  ixs  (TPosition::VECCALC, oIX,   NB);\n"
    )
    new1 = (
        "    //   ===== [v2263 · 唯一变量] `ix`(uint32 字节偏移表) 与 `ixs`(int32 倍长源) 删除 =====\n"
        "    //   D=3 的解交错从 `Gather`（基址 0 B / 4 B / 8 B）改成三条三周期掩码 `GatherMask`：\n"
        "    //   掩码 p 只留交错流里 lane ≡ p (mod 3) 的位 ⇒ `GatherMask` 压实后就**按扫描序**抽出第 p 个分量，\n"
        "    //   与 `Gather` 的 `raw[3k + p]` 逐点相同，但不再需要偏移表（也不再需要它的倍长造表）。\n"
        "    //   落点复用原 `ix`/`ixs` 的 `oIX` 窗口（NB 字 = 8 KB / 16 KB，**零新增 UB**）：\n"
        "    //   三条一槽，槽距 MWUS 字（8 的倍数 ⇒ 32 B 对齐），最多 3 * MWUS <= 9 RetainNB/32 字，恒装得下。\n"
        "    constexpr uint32_t MWUS = ((((uint32_t)NB * 3u + 31u) >> 5) + 7u) & ~7u;   // 槽距（字）\n"
        "    LocalTensor<int32_t>  mk3  (TPosition::VECCALC, oIX,   NB);\n"
    )
    t = replace_once(t, old1, new1, 'P1 decl ix/ixs -> mk3')

    # ------------------------------------------------------------------ P2
    # 种子：`ixs` 的 8 个种子删掉；D=3 改成写三条掩码的 8 个种子字
    old2 = (
        "    const int32_t st = (int32_t)(DD * 4);\n"
        "    for (int32_t j = 0; j < 8; ++j) {\n"
        "        if constexpr (DD != 2) { ixs.SetValue((uint32_t)j, j * st); }\n"
        "        ixf.SetValue((uint32_t)j, (float)j);\n"
        "    }\n"
    )
    new2 = (
        "    for (int32_t j = 0; j < 8; ++j) {\n"
        "        ixf.SetValue((uint32_t)j, (float)j);\n"
        "    }\n"
        "    //   [v2263] 三条三周期掩码的 **3 字种子**（周期 = 3 字 = 96 lane，其余由下方倍长 `Adds` 铺开）：\n"
        "    //     lane L = 32w + b 置位 ⇔ (L - p) % 3 == 0。因 32 % 3 == 2，相位 p 的第 w 个字 = W[(w + p) % 3]，\n"
        "    //     W0 = 0x49249249 / W1 = 0x92492492 / W2 = 0x24924924。位序 LSB-first 由判题实证 `v653-bitscan` 钉死。\n"
        "    //   ⚠️ 种子不能更短、也不必更长：倍长是\"把 [0,k) 平移到 [k,2k)\"，只有 k % 3 == 0 时相位才对，\n"
        "    //     而 3 本身就是 3 的倍数 ⇒ **3 字就是最小自洽种子**。本段与 `RadiusBuildDeintMask<3>`\n"
        "    //     （L768-791，`v2015` 厚路径，判题 8/8 Pass）是同一构造，只把槽距换成 `MWUS`。\n"
        "    //     （第一版我曾用 8 字种子 ⇒ 8 % 3 == 2 ⇒ 从第 8 字起相位整错 ⇒ `c7-d3k8-f16` 红，本地门禁抓到；\n"
        "    //      随后用 24 字修好，但那是 8 与 3 的最小公倍数式的保守解，比本解贵 63 次 `SetValue` ≈ 0.25 µs。）\n"
        "    if constexpr (DD == 3) {\n"
        "        for (uint32_t j = 0; j < 3u; ++j) {\n"
        "            for (uint32_t p = 0; p < 3u; ++p) {\n"
        "                const uint32_t q = (j + p) % 3u;\n"
        "                mk3.SetValue(p * MWUS + j,\n"
        "                             (q == 0u) ? (int32_t)0x49249249\n"
        "                                       : ((q == 1u) ? (int32_t)0x92492492 : (int32_t)0x24924924));\n"
        "            }\n"
        "        }\n"
        "    }\n"
    )
    t = replace_once(t, old2, new2, 'P2 seeds')

    # ------------------------------------------------------------------ P3
    # 掩码倍长铺开：接在 `ixf` 倍长循环之后（同一道 S_V 已经把种子排干）
    old3 = (
        "        if constexpr (DD != 2) { Adds(ixs[sp], ixs, (int32_t)sp * st, c8); }\n"
        "        Adds(ixf[sp], ixf, (float)(int32_t)sp,    c8);   // AICore 禁 `(float)<unsigned>` ⇒ 必须过 int32_t 中转\n"
        "        PipeBarrier<PIPE_V>();\n"
        "    }\n"
    )
    new3 = (
        "        Adds(ixf[sp], ixf, (float)(int32_t)sp,    c8);   // AICore 禁 `(float)<unsigned>` ⇒ 必须过 int32_t 中转\n"
        "        PipeBarrier<PIPE_V>();\n"
        "    }\n"
        "    //   [v2263] 三条掩码倍长铺开：3 字 → `mwu` 字，`nb = min(mwu - k, k)` 逐段翻倍。\n"
        "    //   循环形状**逐字照抄** `RadiusBuildDeintMask<3>`（L784-790，`v2015` 厚路径，判题 8/8 Pass）：\n"
        "    //   每个 k 都是 3 的倍数（3→6→12→24→48→…）⇒ 相位自洽。`Adds<int32_t>` 亦经判题证实\n"
        "    //   （`v719-tabdouble`：`Adds(ixi[L], ixi[0], L*st, m8)` 8/8 Pass）。\n"
        "    //   ⚠️ `nb` 不是 8 的倍数：向量写按 32 B 落盘、多写的尾部落在本槽 `[mwu, MWUS)` 死区（槽距 192 字、\n"
        "    //     32 B 对齐）⇒ 不会被下一条掩码读到。`v2015` 在厚路径上同样多写（那里落在相邻掩码头上，由下一张\n"
        "    //     的种子覆写）⇒ 这个\"尾部溢出量\"在真机上是已知行为，不是新风险。\n"
        "    if constexpr (DD == 3) {\n"
        "        const uint32_t mwu = (nvu * 3u + 31u) >> 5;      // 每条掩码的字数（<= MWUS）\n"
        "        uint32_t k = 3u;\n"
        "        while (k < mwu) {\n"
        "            const uint32_t nb = ((mwu - k) < k) ? (mwu - k) : k;\n"
        "            Adds(mk3[k],             mk3,              (int32_t)0, (int32_t)nb);\n"
        "            Adds(mk3[MWUS + k],      mk3[MWUS],        (int32_t)0, (int32_t)nb);\n"
        "            Adds(mk3[MWUS * 2u + k], mk3[MWUS * 2u],   (int32_t)0, (int32_t)nb);\n"
        "            PipeBarrier<PIPE_V>();\n"
        "            k += nb;\n"
        "        }\n"
        "    }\n"
    )
    t = replace_once(t, old3, new3, 'P3 mask doubling')

    # ------------------------------------------------------------------ P4
    # D=3 解交错本体：Gather x3 -> GatherMask x3（API 形状逐字抄本文件里真机跑过的 D=2 那三处）
    old4 = (
        "    } else {\n"
        "        const uint32_t pf  = (nvu / 64u) * 64u;\n"
        "        const uint32_t pfl = al - pf;\n"
        "        if (pfl > 0u) {\n"
        "            Duplicate(c0[pf], GRID_FAR, pfl);\n"
        "            Duplicate(c1[pf], GRID_FAR, pfl);\n"
        "            if (DD == 3) { Duplicate(c2[pf], GRID_FAR, pfl); }\n"
        "            PipeBarrier<PIPE_V>();\n"
        "        }\n"
        "        Gather(c0, raw, ix, 0u, nvu);\n"
        "        Gather(c1, raw, ix, 4u, nvu);\n"
        "        if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }\n"
        "        PipeBarrier<PIPE_V>();\n"
        "    }\n"
    )
    new4 = (
        "    } else {\n"
        "        //   ===== [v2263 · 唯一变量] 原 `Gather` x3（`ix` 字节偏移表 + `srcBaseAddr` 0/4/8）\n"
        "        //     -> 三周期掩码 `GatherMask` x3（压实 = 步长 3 抽取，按扫描序保序）=====\n"
        "        //   `GatherMask` 的形参表**没有** `srcBaseAddr`（这正是父包 D=3 当初用 `Gather` 的原因），\n"
        "        //   下面这 7 个实参逐字抄本文件里真机跑过的 D=2 三处（L2507/L2510 附近）：\n"
        "        //     7 个实参依次 = int32 dst / int32 src / uint32 掩码 / true / calCount / {1,1,0,0} / rsv\n"
        "        const uint32_t pf  = (nvu / 64u) * 64u;\n"
        "        const uint32_t pfl = al - pf;\n"
        "        if (pfl > 0u) {\n"
        "            Duplicate(c0[pf], GRID_FAR, pfl);\n"
        "            Duplicate(c1[pf], GRID_FAR, pfl);\n"
        "            Duplicate(c2[pf], GRID_FAR, pfl);\n"
        "            PipeBarrier<PIPE_V>();\n"
        "        }\n"
        "        const uint32_t nacnt = nvu * (uint32_t)DD;       // 交错流 lane 数 = 3n（<= 3 * NB）\n"
        "        //   尾字清零：`nacnt` 不是 32 的倍数时，三条掩码最后一个字里 [lb, 32) 的位必须为 0。\n"
        "        //   否则若硬件按 256 B 块处理掩码，会把流外的 lane 也压进来（`rsvdCnt > nvu` ⇒ 越界写）。\n"
        "        //   `nvu` 为偶数时这条不触发（如 c8 的 n=2048），但 c7 的 n=1025 会 → 必须清。\n"
        "        const uint32_t mwu = (nacnt + 31u) >> 5;\n"
        "        const uint32_t lb  = nacnt & 31u;\n"
        "        if (lb != 0u) {\n"
        "            const int32_t keep = (int32_t)((1u << lb) - 1u);\n"
        "            PipeBarrier<PIPE_ALL>();                     // V(倍长铺掩码) -> S(改尾字)\n"
        "            for (uint32_t p = 0; p < 3u; ++p) {\n"
        "                const int32_t wv = mk3.GetValue(p * MWUS + mwu - 1u) & keep;\n"
        "                mk3.SetValue(p * MWUS + mwu - 1u, wv);\n"
        "            }\n"
        "            PipeBarrier<PIPE_ALL>();                     // S(改尾字) -> V(GatherMask 读掩码)\n"
        "        }\n"
        "        LocalTensor<int32_t> rawI = raw.template ReinterpretCast<int32_t>();\n"
        "        uint64_t rsv = 0;\n"
        "        GatherMask(c0.template ReinterpretCast<int32_t>(), rawI, mk3.template ReinterpretCast<uint32_t>(),\n"
        "                   true, nacnt, {1, 1, 0, 0}, rsv);\n"
        "        PipeBarrier<PIPE_V>();\n"
        "        GatherMask(c1.template ReinterpretCast<int32_t>(), rawI,\n"
        "                   mk3[MWUS].template ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv);\n"
        "        PipeBarrier<PIPE_V>();\n"
        "        GatherMask(c2.template ReinterpretCast<int32_t>(), rawI,\n"
        "                   mk3[MWUS * 2u].template ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv);\n"
        "        PipeBarrier<PIPE_V>();\n"
        "    }\n"
    )
    t = replace_once(t, old4, new4, 'P4 deinterleave D=3')

    # ------------------------------------------------------------------ 体检
    if t.count('\r'):
        raise SystemExit('[FATAL] 产出含裸 CR %d 处' % t.count('\r'))
    if t.count('{') != t.count('}'):
        raise SystemExit('[FATAL] 花括号不配对 %d/%d' % (t.count('{'), t.count('}')))
    for bad in ('PRINTF', 'getenv', 'printf'):
        if bad in t:
            raise SystemExit('[FATAL] 产出含 %s' % bad)
    # `ixs` 的用法必须彻底消失（全文件只有本函数用 `ixs.` / `ixs[`；注释里的字样允许留着）。
    #  `st` 不查：另一个函数（`RadiusGridScan`）也有自己的 `st = (int32_t)(DD*4)`，那是父包原样、不动；
    #  P2 的 5 行块由 `replace_once` 保证唯一命中并整块替换。
    for frag in ('ixs.', 'ixs[', 'ixs ('):
        if frag in t:
            raise SystemExit('[FATAL] %s 残留（%d 处）' % (frag, t.count(frag)))
    #   调用计数按"基线 - sum(old) + sum(new)"核（比写死数字稳：注释里也有 `Gather(` 字样）
    exp_g = n_gather0 - sum(o.count('Gather(') for o in (old1, old2, old3, old4)) \
                     + sum(n.count('Gather(') for n in (new1, new2, new3, new4))
    exp_m = n_gm0 - sum(o.count('GatherMask(') for o in (old1, old2, old3, old4)) \
                 + sum(n.count('GatherMask(') for n in (new1, new2, new3, new4))
    if t.count('Gather(') != exp_g:
        raise SystemExit('[FATAL] Gather( 计数 %d，期望 %d' % (t.count('Gather('), exp_g))
    if t.count('GatherMask(') != exp_m:
        raise SystemExit('[FATAL] GatherMask( 计数 %d，期望 %d' % (t.count('GatherMask('), exp_m))

    os.makedirs(os.path.join(OUT, 'op_kernel'), exist_ok=True)
    os.makedirs(os.path.join(OUT, 'op_host'), exist_ok=True)
    for f in FILES:
        src = os.path.join(BASE, f)
        data = t.encode('utf-8') if f == 'op_kernel/radius.cpp' else io.open(src, 'rb').read()
        dst = os.path.join(OUT, f)
        with io.open(dst, 'wb') as fh:
            fh.write(data)

    tot = 0
    for f in FILES:
        b = io.open(os.path.join(OUT, f), 'rb').read()
        if f.endswith(('.cpp', '.h')):
            tot += len(b)
        print('  %-32s %7d B  md5 %s  CRLF=%d' % (f, len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n')))
    print('  四文件合计 %d B (%.1f KB)，上限 390 KB，余量 %d B' % (tot, tot / 1024.0, 390 * 1024 - tot))
    print('  裸 CR %d -> %d ；brace %d/%d ；Gather( %d -> %d ；GatherMask( %d -> %d'
          % (cr0, t.count('\r'), t.count('{'), t.count('}'), n_gather0, t.count('Gather('),
             n_gm0, t.count('GatherMask(')))
    print('[v2263] 生成完成 -> %s' % OUT)


if __name__ == '__main__':
    main()
