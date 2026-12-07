# -*- coding: utf-8 -*-
"""v1932：按**内核内实测**重排 UB 容量常量（TCAP / JRCAP）与平面偏移。

为什么必须改：两个容量闸的实测需求都比我按公式估的大，而且大得**不在同一个地方**：
  ① 格压实（stage B）每格 8 对齐 ⇒ Σ roundup8 ≈ n + 3.9·NC；n=8192/NS=34 实测 cellAcc 尾值 ≈12900。
  ② **行压实（stage A-2）是"每 (行, 1024 点块)"各 8 对齐**，不是每行一次 ⇒ 总占用
     ≈ n + 3.5·NS·ceil(al/1024) = 8192 + 3.5·34·9 ≈ 9260，而不是我原来写的 n + 7·NS = 8430
     （实测 `BAILJ r=32 acc=8760`，JRCAP=8704 差 56 lane ⇒ 整核 fail-closed）。
两平面都在 188 KB 里，只能重分配：TCAP 13552→14208、JRCAP 8704→9472，uEnd 191424（余 1088 B）。
"""
import io

p = 'build/v1932_sort32/arm1932.inc'
t = io.open(p, encoding='utf-8', newline='').read()

PAIRS = [
    # ---- 容量常量 ----
    ('constexpr int32_t V1932_TCAP = 8192 + 4 * 1156 + 736;  // 13552：候选平面容量（含格内 8 对齐填充）',
     'constexpr int32_t V1932_TCAP = 14208;                 // 候选平面容量（含格内 8 对齐填充）'),
    ('//   ⚠️ 为什么是 13552 而不是"n + 4·NC = 12816"：8 对齐填充的**真测量值**比公式大。',
     '//   ⚠️ 为什么是 14208 而不是"n + 4·NC + 128 = 12944"：8 对齐填充的**真测量值**比公式大。'),
    ('//   12816 会让 c6 最大档在**最后一行**差 16~48 lane ⇒ 整核退回（实测 `BAILR row=33 c=16 cellAcc=12704`）。',
     '//   12816 会让 c6 最大档在**最后一行**差 16~48 lane ⇒ 整核退回（实测 `BAILR row=33 c=16 cellAcc=12704`）；\n'
     '//   NS=34 时尾值 ≈12900 ⇒ 12944 只是**平均**锚点，余量必须留到 ≥1 KB（14208-128-12900 ≈ 1180 lane）。'),
    ('//   13552 = 12944 + 608 lane 余量；真正的护栏仍是 in-loop 的 `cellAcc + LANES > TCAP`（fail-closed）。',
     '//   真正的护栏仍是 in-loop 的 `cellAcc + LANES > TCAP`（fail-closed），常量只决定 n=8192 这一档进不进得来。'),
    ('constexpr int32_t V1932_JRCAP = 8704;                 // 行压实容量（n + 7·NS_max = 8192+238 = 8430，+64 门 ⇒ 8704）',
     '// 行压实容量：**每 (行, 1024 点块) 各补到 8 的倍数**（不是每行一次！）⇒\n'
     '//   ≈ n + 3.5·NS·ceil(al/1024) = 8192 + 3.5·34·9 ≈ 9260。留 200 lane 余量 ⇒ 9472。\n'
     '//   ⚠️ 实测反证：JRCAP=8704 时 `BAILJ r=32 acc=8760`（差 56 lane 就整核退回）。\n'
     'constexpr int32_t V1932_JRCAP = 9472;'),

    # ---- 平面偏移（oID 变宽 1280 B、oJR 变宽 3072 B，全部仍 32 B 对齐）----
    ('constexpr uint32_t V1932_oID = 66560u;                // 54208 B：候选 j（格序）',
     'constexpr uint32_t V1932_oID = 66560u;                // 56832 B：候选 j（格序）'),
    ('constexpr uint32_t V1932_oJR = 120768u;               // 34816 B：行压实 j',
     'constexpr uint32_t V1932_oJR = 123392u;               // 37888 B：行压实 j'),
    ('constexpr uint32_t V1932_oCST = 155584u;              // 4864 B：格起点表（阶段 A 期间复用为 0..1023 恒等表）',
     'constexpr uint32_t V1932_oCST = 161280u;              // 4864 B：格起点表（阶段 A 期间复用为 0..1023 恒等表）'),
    ('constexpr uint32_t V1932_oRST = 160448u;              // 320 B：行起点表',
     'constexpr uint32_t V1932_oRST = 166144u;              // 320 B：行起点表'),
    ('constexpr uint32_t V1932_oRAW = 160768u;              // 12288 B：DMA 原始块 / 桶号链临时',
     'constexpr uint32_t V1932_oRAW = 166464u;              // 12288 B：DMA 原始块 / 桶号链临时'),
    ('constexpr uint32_t V1932_oIX8 = 173056u;              // 4096 B：Gather 字节偏移表 8j',
     'constexpr uint32_t V1932_oIX8 = 178752u;              // 4096 B：Gather 字节偏移表 8j'),
    ('constexpr uint32_t V1932_oSCR = 177152u;              // 8576 B：查询临时',
     'constexpr uint32_t V1932_oSCR = 182848u;              // 8576 B：查询临时'),
    ('constexpr uint32_t V1932_uEnd = 177152u + 8576u;      // 185728 <= 188 KB（余 6784 B，全部 32 B 对齐）',
     'constexpr uint32_t V1932_uEnd = 182848u + 8576u;      // 191424 <= 192512（余 1088 B，全部 32 B 对齐）'),

    # ---- 4b) 容量钳的注释里引用的旧常量 ----
    ('    //   NS 公式 3√n/8 在 n=8192 给出 NS=34/NC=1156（**保留**，因为 TCAP 已抬到 13552，\n'
     '    //   4·NC + 128 = 4752 ⇒ 8192+4752 = 12944 ≤ 13552 ✓；当年 TCAP=12816 时会差 16 lane ⇒ 整核退回）。',
     '    //   NS 公式 3√n/8 在 n=8192 给出 NS=34/NC=1156（**保留**，因为 TCAP 已抬到 14208，\n'
     '    //   4·NC + 128 = 4752 ⇒ 8192+4752 = 12944 ≤ 14208 ✓；当年 TCAP=12816 时实测差 16 lane ⇒ 整核退回）。'),
]

for a, b in PAIRS:
    if t.count(a) != 1:
        raise SystemExit('anchor (%d): %r' % (t.count(a), a[:70]))
    t = t.replace(a, b)

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched arm1932.inc: %d pairs' % len(PAIRS))
