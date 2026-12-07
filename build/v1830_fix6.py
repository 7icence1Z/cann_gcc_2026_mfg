# -*- coding: utf-8 -*-
# v1830-fix6：把"精确前进"改回"两趟都按 8 上取整"
#
# 为什么（这是 fix5 引入的隐患，必须修）：
#   fix5 为修"多 chunk 溢出"把压实指针改成精确前进，于是每个桶**第 2 块之后**的
#   `GatherMask(Sid[base + cnt], ...)` 落点基址不再是 8 对齐（32 B）。
#   AGENTS §4 第 1 条：向量写按 32 B 落盘、行跨步必须 32 B 整数倍**且基址对齐**，
#   否则 `ACL error 507035`（vector core exception）。本地桩不校验对齐 ⇒ 本地全绿也看不见。
#   本仓所有先例（`RadiusCellRows` / v626 vecfill）都是**基址对齐、长度可变**，
#   没有"基址非对齐的压实落点"这种东西 —— 不赌，改成对齐。
#
# 修法：数桶趟与压实趟**逐字同**地按 8 上取整（容量 = 末位，两趟必然一致 ⇒ 不再溢出），
#   代价是每个 (桶, 块) 最多浪费 7 槽（桶内缝，毒值填，查询时会白扫几个 lane）。
#   容量上界随之放宽到 `n + 8·NB1·(块数+1)`，`nmem` 同步重算。
import io

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = ROOT + r'\ops\radius\v1830-c6bin2\op_kernel\radius.cpp'

s = io.open(SRC, encoding='utf-8', newline='').read()

# 1) nmem 随"每 (桶,块) 最多 7 槽缝"重算
old_nmem = (
    '    // 点平面 + 三张排序数组的总长：`n + 8·NB1`（桶间对齐缝上界，见闸 17）+ 64（64 对齐读的松弛），\n'
    '    //   再上取整到 64 的倍数 ⇒ `off + al2 ≤ last + 63 ≤ nmem` 成立（命题 3 的边界）。\n'
    '    //   ⚠️ 随 `NB1` 增长必须重算：NB1=24 ⇒ +256；NB1=64 ⇒ +576。\n'
    '    const int64_t nmem = ((n + 8 * (int64_t)NB1 + 64 + 63) / 64) * 64;')
new_nmem = (
    '    // 点平面 + 三张排序数组的总长。上界 = `n + 8·NB1·(块数+1) + 64`：\n'
    '    //   每个 (桶, 块) 最多留 7 个对齐缝（见闸 17 与 fix6 说明），块数 = ⌈n/512⌉。\n'
    '    //   ⚠️ 随 `NB1`/`n` 增长必须重算：NB1=64、n=4400（9 块）⇒ 9520；n=8191（16 块）⇒ 16895 > 16384 ⇒ 闸 15 退回父包。\n'
    '    const int64_t nch  = (n + (int64_t)QCH - 1) / (int64_t)QCH;\n'
    '    const int64_t nmem = ((n + 8 * (int64_t)NB1 * (nch + 1) + 64 + 63) / 64) * 64;')
assert s.count(old_nmem) == 1
s = s.replace(old_nmem, new_nmem, 1)

# 2) 数桶趟：按 8 上取整（与压实趟逐字同）
old_cnt = '            cntb[b] = (int32_t)(cntb[b] + (int32_t)sv);\n        }\n    }'
new_cnt = (
    '            // **与压实趟逐字同**的 8 上取整：两趟的容量与末位因此必然一致（fix5 的溢出就是这么来的）\n'
    '            cntb[b] = (int32_t)((((cntb[b] + (int32_t)sv) + 7) / 8) * 8);\n'
    '        }\n'
    '    }')
assert s.count(old_cnt) == 1, s.count(old_cnt)
s = s.replace(old_cnt, new_cnt, 1)

# 3) 压实趟：运行指针也按 8 上取整（= 落点基址恒 8 对齐）
old_cmp = (
    '            // 运行指针**精确**前进（与数桶趟逐字同）⇒ 末位 = 精确总数 ≤ 容量 round_up8(总数)。\n'
    '            //   千万不能在这里上取整：多 chunk 时每 chunk 都上取整会把末位推到容量之外（v1830 第二按 bug）。\n'
    '            cntb[b] = (int32_t)(cntb[b] + (int32_t)sv);')
new_cmp = (
    '            // 运行指针按 8 上取整 ⇒ 下一块的落点基址仍是 8 对齐（32 B 写粒度的硬要求）。\n'
    '            //   必须与数桶趟**逐字同**上取整，否则容量与末位错开 ⇒ 溢出（v1830 第二按 bug 的成因）。\n'
    '            cntb[b] = (int32_t)((((cntb[b] + (int32_t)sv) + 7) / 8) * 8);')
assert s.count(old_cmp) == 1
s = s.replace(old_cmp, new_cmp, 1)

# 4) 闸 17 的上界与说明
old_g = (
    '    if ((int64_t)tot > n + (int64_t)(8 * NB1)) { V1830_GATE(17); RadiusSpin(a.o0, 17); return false; }')
new_g = (
    '    if ((int64_t)tot > n + (int64_t)(8 * NB1) * (nch + 1)) { V1830_GATE(17); RadiusSpin(a.o0, 17); return false; }')
assert s.count(old_g) == 1
s = s.replace(old_g, new_g, 1)

old_gc = '    // 上界：每桶最多补 7 个对齐缝 ⇒ tot ≤ n + 8·NB1；配合 nmem ≥ n+384 必有 tot+64 ≤ nmem。'
new_gc = '    // 上界：每个 (桶,块) 最多补 7 个对齐缝 ⇒ tot ≤ n + 8·NB1·(块数+1)；配合 nmem 的同一算式必有 tot+64 ≤ nmem。'
assert s.count(old_gc) == 1
s = s.replace(old_gc, new_gc, 1)

io.open(SRC, 'w', encoding='utf-8', newline='\n').write(s)
print('fix6 已应用：两趟同 8 上取整 + nmem/gate17 重算 (%d B)' % len(s))
