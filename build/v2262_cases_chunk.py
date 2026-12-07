# -*- coding: utf-8 -*-
# =====================================================================
# [v2262] 分块扫描路（`chunky == true`）专项用例表
#
# 为什么必须有这张表：官方 34 例里**没有一条**进 `chunky` 分支 ——
#   `c8` 的 n=8192（> 2048 ⇒ 厚路径）、`c7` 的 n=1025（nq=4 > Tb0）
#   ⇒ 34/34 全绿对分块路**零覆盖**（AGENTS §9-⑳ 的同一类盲点）。
#   批 `lb-c8-m28-b10` 是现有薄表里唯一真进分块路的用例（实测抓到并修掉一个
#   "每块把 cS 重置成 -1" 的致命 bug），但只有 1 条、只覆盖 r=6.0、只覆盖 D=2/k=8。
#
# 表 = (name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns)
#   覆盖轴：
#     A 命中密度 1%→40%（`r` 单调放大；决定早退在第几块触发）
#     B dtype f32（走 `!FP16` 的 `nf8` 分支，与 f16 的 `nfh` 分支互不覆盖）
#     C D=3（`ix`/`ixs` 必须跨块存活 —— 这是 `oCSC` 迁址的唯一验证点）
#     D 块边界：n=512（单块对照，应走老路）/ 513 / 1024 / 1537（尾块只 1 点）
#     E k 非 8 的整数倍（k=5 ⇒ kk8=8 > kk ⇒ 走通用尾声）/ k=64 / k=1
#     F `ignore_same_index`：`j == qi` 必须按**全局** qi 剔除（分块后 `qi` 不再等于 lane 号）
#     G `bn=20` 判题拓扑（AGENTS §9-⑳：`bn=1` 的门禁对每核工作量零覆盖）
#
# 生成：python -B build/v2262_cases_chunk.py
# 用法：python -B build/v2225_gate.py --pkg=<包名> --cases=file:build/v2262_cases_chunk.json
# =====================================================================
import io
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'v2262_cases_chunk.json')

ROWS = []


def add(prefix, n, m, d, k, r, dt, ign=0, same=False, bx=1, by=2, bn=14):
    ROWS.append(['%s-n%d-m%d-d%dk%d-r%g-%s-b%d' % (prefix, n, m, d, k, r, dt, bn),
                 n, m, d, k, r, dt, ign, same, 400, bx, by, [bn]])


# ---- A. 命中密度扫描（D=2 / f16 / n=2048 / bn=14 ⇒ 每核 2 条 ⇒ 进分块）
#    `r` 是本套 x/y 坐标尺度下的半径；命中数 ~ r^2（D=2）⇒ 1.0 → 60.0 跨约 3.6 个数量级
for r in (1.0, 3.0, 6.0, 12.0, 30.0, 60.0):
    add('chk-a', 2048, 28, 2, 8, r, 'f16')

# ---- B. fp32（`!FP16` ⇒ `nf8 = ceil8(clen*DD)` 那条 DMA 分支）
for r in (6.0, 30.0):
    add('chk-b', 2048, 28, 2, 8, r, 'f32')

# ---- C. D=3（`Gather×3` 的 `ix`/`ixs` 建表只做一次，必须跨块存活）
add('chk-c', 1025, 28, 3, 8, 6.0, 'f16')
add('chk-c', 2048, 28, 3, 8, 30.0, 'f16')

# ---- D. 块边界（n=512 是单块对照：`nvf > CSU` 为假 ⇒ 必须仍走老路）
add('chk-d', 512, 28, 2, 8, 6.0, 'f16')
add('chk-d', 513, 28, 2, 8, 6.0, 'f16')
add('chk-d', 1024, 28, 2, 8, 6.0, 'f16')
add('chk-d', 1537, 28, 2, 8, 6.0, 'f16')

# ---- E. k 的形态
add('chk-e', 2048, 28, 2, 5, 6.0, 'f16')
add('chk-e', 2048, 28, 2, 5, 30.0, 'f16')
add('chk-e', 2048, 28, 2, 64, 60.0, 'f16')
add('chk-e', 2048, 28, 2, 1, 30.0, 'f16')

# ---- F. ignore_same_index（`d2` 毒化用 `pp = qi - cbase`，跨块极易写错）
#    ⚠️ 必须 `same=True`（查询点集 == 点集）才真能出现 `j == qi` 的对；`ign=1` 单独不够
#      —— 实测 `ign=1, same=False` 的两条对 `pp = qi` 变异**不敏感**（无匹配对 ⇒ 两版都不毒化）。
#    `same=True` 要求 m == n，而分块又要求 nq <= Tb0 ≈ 4 ⇒ 只能靠大 bn 把 nq 压到 4。
ROWS.append(['chk-f-same-n2048-d2k8-f16-b512', 2048, 2048, 2, 8, 12.0, 'f16', 1, True, 400, 1, 2, [512]])
ROWS.append(['chk-f-same-n2048-d3k8-f16-b512', 2048, 2048, 3, 8, 12.0, 'f16', 1, True, 400, 1, 2, [512]])
ROWS.append(['chk-f-same-n1024-d2k8-f16-b256', 1024, 1024, 2, 8, 12.0, 'f16', 1, True, 400, 1, 2, [256]])
ROWS.append(['chk-f-same-n1024-d3k8-f16-b256', 1024, 1024, 3, 8, 12.0, 'f16', 1, True, 400, 1, 2, [256]])
#    非 same 的 ign 档仍留着（便宜，且 `ignSame` 恒假时就是老路径的对照）
add('chk-f', 2048, 28, 2, 8, 12.0, 'f16', ign=1)
add('chk-f', 2048, 28, 3, 8, 12.0, 'f16', ign=1)

# ---- G. 判题拓扑 bn=20（每核工作量与 bn=1/14 不同）
add('chk-g', 2048, 40, 2, 8, 6.0, 'f16', bn=20)
add('chk-g', 2048, 40, 2, 8, 30.0, 'f16', bn=20)

with io.open(OUT, 'w', encoding='utf-8', newline='\n') as f:
    json.dump(ROWS, f, ensure_ascii=False, indent=1)
print('[v2262_cases_chunk] %d 例 -> %s' % (len(ROWS), OUT))
for r in ROWS:
    print('   %-42s n=%-5d m=%-4d d=%d k=%-3d r=%-5g %s ign=%d same=%d bn=%s'
          % (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], int(bool(r[8])), r[12]))
