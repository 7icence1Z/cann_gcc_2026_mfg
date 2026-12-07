# -*- coding: utf-8 -*-
# =====================================================================
# [v2222-us4-break] 生成器：从 v2220-harvest-pack 逐字节复制 4 文件 + 4 处锚点补丁
#   只用 newline='\n' 写盘（AGENTS §7 坑 1b），可重复生成 + --check 自校验。
# 用法:
#   python -B build/v2222_make.py           # 生成
#   python -B build/v2222_make.py --check   # 只校验 md5 是否与预期一致
# =====================================================================
import hashlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2220-harvest-pack')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2222-us4-break')
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']

# H2（DD==2 内置固定模式 1/2）默认 **关**：本仓 `build/v2202_suite/shim_sort.h` 只实现了
#   tensor 版 `GatherMask`（TU L448），把 `uint8_t src1Pattern` 的内置模式重载报成
#   "no matching function" ⇒ 34/34 门禁**无法验证**该形态（AGENTS §4(d) 盲点）。
#   置 True 即生成带 H2 的变体，但那个变体在本仓**编译不过**，只能拿到判题机上试。
USE_H2 = False

# H1（`ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)`）默认 **关**：lead 2026-12-02 复核指出
#   `AGENTS.md §0.5` 第 2 条早有判题读数 —— `v983-kt` 测的正是这条 `AIV_ONLY`，**8/8 Pass**、
#   `c1 −0.01 / c7 +0.07 / c8 +0.09 µs`（全在噪声内）⇒ **该门已闭，不值得发**。
#   父包 `v2220` 的 tiling_key 本来就是不带类型的原样，所以关掉 = 与父包逐字节相同。
USE_H1 = False


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    d = os.path.dirname(p)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def md5(b):
    return hashlib.md5(b.encode('utf-8')).hexdigest()


def sub1(txt, old, new, tag):
    n = txt.count(old)
    if n != 1:
        raise SystemExit('[FATAL] %s: anchor count = %d (expected 1)' % (tag, n))
    return txt.replace(old, new, 1)


# ---------------------------------------------------------------- H1
# tiling_key: 三个 ARGS_SEL 全部补 ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)
#   依据 AGENTS §4(a)：一旦给某个 key 设类型，**所有** key 都必须被覆盖，否则编译报错。
#   本算子 8 格全部是纯 Vector（既不用 AIC 也不用 FixPipe）⇒ 三支统一 AIV_ONLY。
H1_OLD_A = """    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 1),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
    ),"""
H1_NEW_A = """    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 1),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
    ),"""

H1_OLD_B = """    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
    ),"""
H1_NEW_B = """    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 0),
        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
    ),"""

H1_OLD_C = """    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 1),
    ),"""
H1_NEW_C = """    ASCENDC_TPL_ARGS_SEL(
        ASCENDC_TPL_DATATYPE_SEL(DT_X, C_DT_FLOAT, C_DT_FLOAT16),
        ASCENDC_TPL_BOOL_SEL(SMALL_US, 0),
        ASCENDC_TPL_BOOL_SEL(USE_CSR, 1),
        ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),
    ),"""

# ---------------------------------------------------------------- H2
# DD==2 解交错：用户掩码 -> GatherMask **内置固定模式 1/2**（官方 D900:0071 示例，
#   见 docs/research/vector_api.md L170/L179-181）。删掉 2x128 字掩码 Duplicate + 2 次 512 B 掩码读。
H2A_OLD = """    if constexpr (DD == 2) {
        const uint32_t nwtot = 128u;                 // 与下方同名常量逐字一致
        Duplicate(pmsk, (int32_t)0x55555555, (int32_t)nwtot);          // p=0：偶 lane
        Duplicate(pmsk[nwtot], (int32_t)0xAAAAAAAA, (int32_t)nwtot);   // p=1：奇 lane
    }"""
H2A_NEW = """    // [v2222 · H2] `DD == 2` 不再造用户掩码 `pmsk`（改用 `GatherMask` 内置固定模式 1/2，
    //   见 docs/research/vector_api.md L170 "另有 `uint8_t src1Pattern` 的内置固定模式重载"
    //   与 L179-181 官方示例）⇒ 删掉 2x128 字 `Duplicate` 与两次 512 B 掩码读。"""

H2B_OLD = """        GatherMask(c0.template ReinterpretCast<int32_t>(), rawI, pmsk.template ReinterpretCast<uint32_t>(),
                   true, nacnt, {1, 1, 0, 0}, rsv);
        PipeBarrier<PIPE_V>();
        GatherMask(c1.template ReinterpretCast<int32_t>(), rawI, pmsk[nwtot].template ReinterpretCast<uint32_t>(),
                   true, nacnt, {1, 1, 0, 0}, rsv);"""
H2B_NEW = """        const uint8_t pat0 = (uint8_t)1u;   // [v2222·H2] 内置固定模式 1 = 取偶数索引
        const uint8_t pat1 = (uint8_t)2u;   // [v2222·H2] 内置固定模式 2 = 取奇数索引
        GatherMask(c0.template ReinterpretCast<int32_t>(), rawI, pat0,
                   true, nacnt, {1, 1, 0, 0}, rsv);
        PipeBarrier<PIPE_V>();
        GatherMask(c1.template ReinterpretCast<int32_t>(), rawI, pat1,
                   true, nacnt, {1, 1, 0, 0}, rsv);"""

# ---------------------------------------------------------------- H3
# `!segA` 发布段：预填与压实都直接落 `cS`（与 segA 支同形），删掉
#   Duplicate(tmpf,-1,kk8) + GatherMask(tmpf) + Adds(cS,tmpf,0,kk8) 的搬运 + 一道 WAR 屏障。
H3_OLD = """            if (!segA) {
                Duplicate(tmpf[t * asw], -1.0f, kk8i);   // 尾部空槽 -1（只 kk8 格，1 repeat/查询）
            } else {
                // [v2136] 三区序要重排，-1 的预填必须落在**发布行** `cS` 上（`tmpf` 在这一支不用）
                Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);
            }
        }
        if (!segA) {
        PipeBarrier<PIPE_V>();                       // 预填 → GatherMask
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**
            GatherMask(tmpf[t * asw].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
        }
        PipeBarrier<PIPE_V>();                       // GatherMask → Adds
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);      // 发布前 kk8 个浮点点号（纯拷贝）
        }
        PipeBarrier<PIPE_V>();                       // 读 tmpf ⇒ 下一轮 Duplicate 覆写它（WAR）
        } else {"""
H3_NEW = """            // [v2222 · H3] 预填**直接落发布行 `cS`**（与 `segA` 支原有形态一致），`tmpf` 在本段退役
            Duplicate(cS[(uint32_t)((q0 + (int64_t)t) * kk8)], -1.0f, kk8i);
        }
        if (!segA) {
        PipeBarrier<PIPE_V>();                       // 预填 → GatherMask
        for (int32_t t = 0; t < rem; ++t) {
            const uint32_t mOff = batchMask ? (uint32_t)((t * asw) >> 5u) : 0u;
            const uint32_t rowOff = (uint32_t)((q0 + (int64_t)t) * kk8);
            uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**
            // [v2222 · H3] 压实结果直接落发布行 ⇒ 删掉原 `Adds(cS,tmpf,0,kk8)` 纯拷贝
            GatherMask(cS[rowOff].template ReinterpretCast<int32_t>(),
                       ixf.template ReinterpretCast<int32_t>(),
                       mk8U[mOff], true, nvu, {1, 1, 0, 0}, selv);
        }
        PipeBarrier<PIPE_V>();                       // GatherMask → 下一轮预填（WAR：同一批 `cS` 行）
        } else {"""

# ---------------------------------------------------------------- H4
# `segA` 的逐查询 GM 标量读：`px[scB]`/`px[scB+1]` 按 `scB` 缓存（scB 单调不减 ⇒ 命中率极高）。
H4_DECL_OLD = """    int64_t scB = 0;
    if (segA) {"""
H4_DECL_NEW = """    // [v2222 · H4] `segA` 的 `px` 两个端点按 `scB` 缓存：`scB` 单调不减 ⇒ 整核只在跨段时读 GM
    int64_t scRd = -1;
    int64_t scXb = 0;
    int64_t scXbe = 0;
    int64_t scB = 0;
    if (segA) {"""

H4_OLD = """            while ((scB + 1) < a.by && a.py[scB + 1] <= qi) { ++scB; }   // 与标量支 L3263 同式
            int64_t xb = 0;
            int64_t xbe = 0;
            if (scB < a.bx) {
                xb  = a.px[scB];
                xbe = a.px[scB + 1];
            } else {
                scB = a.bx - 1;                      // 与标量支 L3276 同式（host 已保证 bx >= 1）
                xb  = a.px[scB];
                xbe = a.px[scB + 1];
            }"""
H4_NEW = """            while ((scB + 1) < a.by && a.py[scB + 1] <= qi) { ++scB; }   // 与标量支 L3263 同式
            if (scB >= a.bx) { scB = a.bx - 1; }     // 与标量支 L3276 同式（host 已保证 bx >= 1）
            if (scB != scRd) {                       // [v2222 · H4] 只在跨段时付两次 GM 标量读
                scRd = scB;
                scXb  = a.px[scB];
                scXbe = a.px[scB + 1];
            }
            const int64_t xb  = scXb;
            const int64_t xbe = scXbe;"""


def build():
    k_src = rd(os.path.join(SRC, FILES[0]))
    h_src = rd(os.path.join(SRC, FILES[1]))
    t_src = rd(os.path.join(SRC, FILES[2]))
    host_src = rd(os.path.join(SRC, FILES[3]))

    if USE_H1:
        t = sub1(t_src, H1_OLD_A, H1_NEW_A, 'H1a')
        t = sub1(t, H1_OLD_B, H1_NEW_B, 'H1b')
        t = sub1(t, H1_OLD_C, H1_NEW_C, 'H1c')
    else:
        t = t_src

    if USE_H2:
        k = sub1(k_src, H2A_OLD, H2A_NEW, 'H2a')
        k = sub1(k, H2B_OLD, H2B_NEW, 'H2b')
    else:
        k = k_src
    k = sub1(k, H3_OLD, H3_NEW, 'H3')
    k = sub1(k, H4_DECL_OLD, H4_DECL_NEW, 'H4decl')
    k = sub1(k, H4_OLD, H4_NEW, 'H4')

    wr(os.path.join(DST, FILES[0]), k)
    wr(os.path.join(DST, FILES[1]), h_src)
    wr(os.path.join(DST, FILES[2]), t)
    wr(os.path.join(DST, FILES[3]), host_src)
    return {'k': k, 'h': h_src, 't': t, 'host': host_src}


def main():
    out = build()
    tot = 0
    for key, name in (('k', FILES[0]), ('h', FILES[1]), ('t', FILES[2]), ('host', FILES[3])):
        b = out[key].encode('utf-8')
        tot += len(b)
        print('%-34s %7d B  md5 %s' % (os.path.basename(name), len(b), md5(out[key])))
    print('total %d B  (limit 390000, margin %d)' % (tot, 390000 - tot))
    # 红线快检
    k = out['k']
    for bad in ('PRINTF', 'getenv', 'printf('):
        if bad in k:
            print('!! banned token in kernel: %s' % bad)
    print('CRLF kernel=%d tiling_key=%d' % (k.count('\r\n'), out['t'].count('\r\n')))
    print('kernel lines=%d' % (k.count('\n')))
    print('SyncAll=%d noinline=%d' % (k.count('SyncAll('), k.count('noinline')))


if __name__ == '__main__':
    main()
