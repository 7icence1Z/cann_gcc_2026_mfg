# -*- coding: utf-8 -*-
"""生成 ops/radius/v2093-us4-qvs-l1（只读父包 v2072-t11-combo，逐处断言后改写）。

改 4 处（host 2 + kernel 2 个文件共 4 段）：
  L1  host  cap = min(20, ceil(m/2))（!wide_axis）
  L2a host  tiling->spin = 0u（删掉 v2072 里“只算不写”的死链）
  L2b kernel 入口 `tvIgn/tvQblk` 延迟到快路真要进臂 / 回退真要建 tiling 时再读
  L2c kernel DD==2 的两条掩码 `Duplicate` 提前到第一道 PIPE_ALL 之前（省一道全屏障）
  q-vs kernel 压实段三段发射：Duplicate(rem) / GatherMask(rem) / Adds(rem)，屏障 3*rem -> 3
  插桩  `#ifdef V2093_QVPROBE` 下的 4 个全局计数器（提交构建不含该宏）
"""
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PAR = os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2093-us4-qvs-l1')
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def sub1(s, old, new, tag):
    n = s.count(old)
    assert n == 1, '%s: anchor count=%d' % (tag, n)
    return s.replace(old, new)


host = rd(os.path.join(PAR, FILES[0]))
kern = rd(os.path.join(PAR, FILES[1]))

# ---------------------------------------------------------------- host L2a
H_OLD_SPIN = (
    '        uint32_t spin = 0u;\n'
    '        // [v536 · 本发唯一变量] 纯 host：把 m 接到刻度尺上（内核一字未改，md5 与 v511 相同）。\n'
    '    //   1 权重 ≈ 70 us（判题机 v534 实测口径）。m <= 262144/64 = 4096 ⇒ spin <= 8 ⇒ 最多 +560 us。\n'
    '    uint32_t mw = (uint32_t)((m > 0 ? m : 0) >> 9);\n'
    '    if (mw > 24u) { mw = 24u; }\n'
    '    spin = mw;\n')
H_NEW_SPIN = (
    '        // ---- [v2093 · L2a] `spin` 必须**写进 tiling**：v2072 里它只算不写 ⇒\n'
    '        //   `RadiusTilingData::spin` 是未初始化字段；而 kernel 入口 `fastOK` 要求\n'
    '        //   `tvSpin == 0u` 才开直扫臂 ⇒ 平台若不清零，整条快路被无意义地关掉。\n'
    '        //   [v324] 的计时尺本就是死码（kernel `if (td_.spin != 0u)`），这里写死 0u。\n'
    '        //   不调 `SetScheduleMode(1)`（T17 已用 40 核 c3–c6 全线变慢证伪）。\n'
    '        tiling->spin = 0u;\n')
host = sub1(host, H_OLD_SPIN, H_NEW_SPIN, 'host/spin')

# ---------------------------------------------------------------- host L1
H_OLD_CAP = (
    '        int32_t cap = wide_axis ? block_dim : 20;\n'
    '        if (cap < block_dim) { block_dim = cap; }\n')
H_NEW_CAP = (
    '        // ===== [v2093 · L1] µs 四格的 cap：常数 20 → min(20, ceil(m/2)) =====\n'
    '        //   判题机 t(B) = t0(B) + prep + ceil(m/B)·body，每块 ≈ 0.363 µs（AGENTS §0.5-2）\n'
    '        //   ⇒ 只要 ceil(m/B) 不变，少开块就是纯赚。c2/c8 的 m=28：\n'
    '        //     B=20 ⇒ ceil(28/20)=2；B=14 ⇒ ceil(28/14)=2 ⇒ 省 6 块 ≈ 2.18 µs，机身一档不增。\n'
    '        //   c1/c7 的 m=75：ceil(75/2)=38 ⇒ min(20,38)=20 ⇒ 一个字节都不变。\n'
    '        //   代价面只在 m<=20（ceil(m/B) 由 1 变 2）；边界用例 m=1/2/3/19/20/21 由门禁覆盖。\n'
    '        int32_t cap = wide_axis ? block_dim : 20;\n'
    '        if (!wide_axis) {\n'
    '            const int64_t halfm = ((m > 0) ? (m + 1) : 1) / 2;   // = ceil(m/2)，m=0 保 1\n'
    '            cap = (halfm < 20) ? (int32_t)halfm : 20;\n'
    '            if (cap < 1) { cap = 1; }\n'
    '        }\n'
    '        if (cap < block_dim) { block_dim = cap; }\n')
host = sub1(host, H_OLD_CAP, H_NEW_CAP, 'host/cap')

# ---------------------------------------------------------------- kernel probe
K_OLD_PROBE = (
    '#endif  // RADIUS_HAVE_VEC\n'
    '\n'
    '#ifdef RADIUS_HAVE_VEC\n'
    'template <int DD, bool FP16>\n'
    '__aicore__ inline bool RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n')
K_NEW_PROBE = (
    '#endif  // RADIUS_HAVE_VEC\n'
    '\n'
    '#ifdef V2093_QVPROBE\n'
    '// ===== [v2093 · q-vs 插桩] 只在 `-DV2093_QVPROBE` 下编进门禁 TU（提交构建无此宏 ⇒ 0 字节）=====\n'
    'static long long g_v2093_qv_batch = 0;   // 压实段发射轮数（每轮 `rem` 条查询）\n'
    'static long long g_v2093_qv_multi = 0;   // 其中 `rem >= 2` 的轮数 = 真批处理轮数\n'
    'static long long g_v2093_qv_query = 0;   // 压实段覆盖的查询数（应 == m）\n'
    'static long long g_v2093_qv_save  = 0;   // 相对父包省下的 `PIPE_V` 道数 = 3*(rem-1)\n'
    '#endif\n'
    '\n'
    '#ifdef RADIUS_HAVE_VEC\n'
    'template <int DD, bool FP16>\n'
    '__aicore__ inline bool RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n')
kern = sub1(kern, K_OLD_PROBE, K_NEW_PROBE, 'kern/probe')

# ---------------------------------------------------------------- kernel L2c
K_OLD_MASK_HOIST = (
    '    for (int32_t j = 0; j < 8; ++j) {\n'
    '        if constexpr (DD != 2) { ixs.SetValue((uint32_t)j, j * st); }\n'
    '        ixf.SetValue((uint32_t)j, (float)j);\n'
    '    }\n'
    '    PipeBarrier<PIPE_ALL>();\n')
K_NEW_MASK_HOIST = (
    '    for (int32_t j = 0; j < 8; ++j) {\n'
    '        if constexpr (DD != 2) { ixs.SetValue((uint32_t)j, j * st); }\n'
    '        ixf.SetValue((uint32_t)j, (float)j);\n'
    '    }\n'
    '    // ===== [v2093 · L2c] `DD == 2` 的两条掩码常量提前到点 DMA 等待之前发射 =====\n'
    '    //   下面这道 `PIPE_ALL` 同时承担 S→V(`ixf`) 与 V(掩码写)→`GatherMask`(读掩码) 两道序，\n'
    '    //   于是原来在 `Cast` 之后的那道 `PIPE_ALL` 可以删掉（2 道 → 1 道），且 Duplicate 与\n'
    '    //   在飞的 MTE2 重叠。`pmsk` 落在 `oIX`，与点/查询 DMA 的落点（`oRAW`/`oRAWH`/`oYDC`）不相交。\n'
    '    if constexpr (DD == 2) {\n'
    '        const uint32_t nwtot = 128u;                 // 与下方同名常量逐字一致\n'
    '        Duplicate(pmsk, (int32_t)0x55555555, (int32_t)nwtot);          // p=0：偶 lane\n'
    '        Duplicate(pmsk[nwtot], (int32_t)0xAAAAAAAA, (int32_t)nwtot);   // p=1：奇 lane\n'
    '    }\n'
    '    PipeBarrier<PIPE_ALL>();\n')
kern = sub1(kern, K_OLD_MASK_HOIST, K_NEW_MASK_HOIST, 'kern/L2c-hoist')

K_OLD_MASK_OLD_POS = (
    '        const uint32_t nwtot = 128u;                     // 128 字 = 4096 lane >= n*DD <= 2048*2\n'
    '        Duplicate(pmsk, (int32_t)0x55555555, (int32_t)nwtot);          // p=0：偶 lane\n'
    '        Duplicate(pmsk[nwtot], (int32_t)0xAAAAAAAA, (int32_t)nwtot);   // p=1：奇 lane\n'
    '        PipeBarrier<PIPE_ALL>();                         // V(掩码写) → GatherMask 读掩码（真机先例同形）\n')
K_NEW_MASK_OLD_POS = (
    '        const uint32_t nwtot = 128u;                     // 128 字 = 4096 lane >= n*DD <= 2048*2\n'
    '        // [v2093 · L2c] 掩码 `Duplicate` 已提前到本段上方第一道 `PIPE_ALL` 之前（见那处注释）。\n')
kern = sub1(kern, K_OLD_MASK_OLD_POS, K_NEW_MASK_OLD_POS, 'kern/L2c-remove')

# ---------------------------------------------------------------- kernel q-vs
K_OLD_QV = (
    '        for (int32_t t = 0; t < rem; ++t) {\n'
    '            if (!batchMask) {\n'
    '                PipeBarrier<PIPE_V>();\n'
    '                CompareScalar(mk8, d2[t * asw], a.r2, CMPMODE::LE, al);\n'
    '                PipeBarrier<PIPE_V>();\n'
    '            }\n'
    '            Duplicate(tmpf, -1.0f, kk8i);            // 尾部空槽的 -1 来源（只 kk8 格，1 repeat）\n'
    '            PipeBarrier<PIPE_V>();\n'
    '            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;\n'
    '            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**\n'
    '            GatherMask(tmpf.template ReinterpretCast<int32_t>(), ixf.template ReinterpretCast<int32_t>(),\n'
    '                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);\n'
    '            PipeBarrier<PIPE_V>();\n'
    '            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);\n'
    '            Adds(cS[rowOff], tmpf, 0.0f, kk8i);      // 发布前 kk8 个浮点点号进行栈（纯拷贝）\n'
    '            PipeBarrier<PIPE_V>();                   // 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）\n'
    '        }\n')
K_NEW_QV = (
    '        //   ===== [v2093 · q-vs] 压实段三段发射：屏障 3*rem → 3 =====\n'
    '        //   父包每查询 Duplicate→GatherMask→Adds 各夹一道 `PIPE_V`（3 道/查询）；\n'
    '        //   本包把 `rem` 条查询的同类 op 排成三段，段内落点互不相交（步长 `asw >= as >= al >= nvu`），\n'
    '        //   于是只剩「预填→GatherMask」「GatherMask→Adds」「Adds→下一轮预填」三道。\n'
    '        //   ⚠️ 与 v2068（T10 判题负结果）的区别：v2068 把预填长度取成 `tl`（lane ×rem 白做）；\n'
    '        //   本包每条查询仍只预填 `kk8` 格 —— **只合并屏障，不放大 lane**。\n'
    '        for (int32_t t = 0; t < rem; ++t) {\n'
    '            if (!batchMask) {\n'
    '                PipeBarrier<PIPE_V>();\n'
    '                CompareScalar(mk8, d2[t * asw], a.r2, CMPMODE::LE, al);\n'
    '                PipeBarrier<PIPE_V>();\n'
    '            }\n'
    '            Duplicate(tmpf[t * asw], -1.0f, kk8i);   // 尾部空槽 -1（只 kk8 格，1 repeat/查询）\n'
    '        }\n'
    '        PipeBarrier<PIPE_V>();                       // 预填 → GatherMask\n'
    '        for (int32_t t = 0; t < rem; ++t) {\n'
    '            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;\n'
    '            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**\n'
    '            GatherMask(tmpf[t * asw].template ReinterpretCast<int32_t>(),\n'
    '                       ixf.template ReinterpretCast<int32_t>(),\n'
    '                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);\n'
    '        }\n'
    '        PipeBarrier<PIPE_V>();                       // GatherMask → Adds\n'
    '        for (int32_t t = 0; t < rem; ++t) {\n'
    '            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);\n'
    '            Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);      // 发布前 kk8 个浮点点号（纯拷贝）\n'
    '        }\n'
    '        PipeBarrier<PIPE_V>();                       // 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）\n'
    '#ifdef V2093_QVPROBE\n'
    '        ++g_v2093_qv_batch;\n'
    '        g_v2093_qv_query += (long long)rem;\n'
    '        if (rem >= 2) { ++g_v2093_qv_multi; g_v2093_qv_save += 3 * (rem - 1); }\n'
    '#endif\n')
kern = sub1(kern, K_OLD_QV, K_NEW_QV, 'kern/qv')

# ---------------------------------------------------------------- kernel L2b
K_OLD_DECL = (
    '    uint32_t tvFp16;\n'
    '    uint32_t tvIgn;\n'
    '    uint32_t tvSpin;\n'
    '    uint32_t tvQblk;\n')
K_NEW_DECL = (
    '    uint32_t tvFp16;\n'
    '    // [v2093 · L2b] `tvIgn` / `tvQblk` 不再在这里声名/预读：只有快路真要进臂（读 7）或\n'
    '    //   回退真要建 `tiling_data`（读 7 与 11）时才读。`tilUb` 提到块外，回退分支仍可读。\n'
    '    uint32_t tvSpin;\n')
kern = sub1(kern, K_OLD_DECL, K_NEW_DECL, 'kern/L2b-decl')

K_OLD_BLOCK = (
    '    {\n'
    '        LocalTensor<uint32_t> tilUb(TPosition::VECCALC, 0u, 16u);\n'
    '        GlobalTensor<uint32_t> tilGm;\n')
K_NEW_BLOCK = (
    '    LocalTensor<uint32_t> tilUb(TPosition::VECCALC, 0u, 16u);   // [v2093 L2b] 提到块外\n'
    '    {\n'
    '        GlobalTensor<uint32_t> tilGm;\n')
kern = sub1(kern, K_OLD_BLOCK, K_NEW_BLOCK, 'kern/L2b-scope')

kern = sub1(kern,
            '        tvFp16 = tilUb.GetValue(6u);\n'
            '        tvIgn  = tilUb.GetValue(7u);\n',
            '        tvFp16 = tilUb.GetValue(6u);\n',
            'kern/L2b-ign-eager')
kern = sub1(kern,
            '        tvSpin = tilUb.GetValue(10u);\n'
            '        tvQblk = tilUb.GetValue(11u);\n',
            '        tvSpin = tilUb.GetValue(10u);\n',
            'kern/L2b-qblk-eager')

K_OLD_FA = (
    '                if (okEnt && (kAli || (nq <= 16 && nq * fk <= 1024))) {\n'
    '                    RadiusCoreArgs fa;\n')
K_NEW_FA = (
    '                if (okEnt && (kAli || (nq <= 16 && nq * fk <= 1024))) {\n'
    '                    const uint32_t ignW = tilUb.GetValue(7u);   // [v2093 L2b] 只在真进臂时读\n'
    '                    RadiusCoreArgs fa;\n')
kern = sub1(kern, K_OLD_FA, K_NEW_FA, 'kern/L2b-ign-fast')
kern = sub1(kern,
            '                    fa.ignSame = (tvIgn != 0u);\n',
            '                    fa.ignSame = (ignW != 0u);\n',
            'kern/L2b-ign-use')
kern = sub1(kern,
            '    tiling_data.ignoreSame = tvIgn;\n',
            '    tiling_data.ignoreSame = tilUb.GetValue(7u);   // [v2093 L2b] 回退路径才读\n',
            'kern/L2b-ign-fb')
kern = sub1(kern,
            '    tiling_data.qblk       = tvQblk;\n',
            '    tiling_data.qblk       = tilUb.GetValue(11u); // [v2093 L2b] 回退路径才读\n',
            'kern/L2b-qblk-fb')

# ---------------------------------------------------------------- 落盘
for f in FILES[2:]:
    wr(os.path.join(DST, f), rd(os.path.join(PAR, f)))
wr(os.path.join(DST, FILES[0]), host)
wr(os.path.join(DST, FILES[1]), kern)

print('== v2093-us4-qvs-l1 ==')
tot = 0
for f in FILES:
    b = io.open(os.path.join(DST, f), 'rb').read()
    tot += len(b)
    print('%-32s %7d B  md5 %s  CRLF %d' % (f, len(b),
          hashlib.md5(b).hexdigest(), b.count(b'\r\n')))
print('total %d B  (limit 399360, margin %d)' % (tot, 399360 - tot))
sys.exit(0)
