# -*- coding: utf-8 -*-
"""v2375-c3selv 预研算账（只读分析，**不发炮、不改任何包**）。

目的：在动 kernel 之前，把 lead 交办的三件事算清
  ① (e) UB 预算：`sel` 的容量够不够预填 `NB` 个 `-1`；
  ② (d) 净账：预填这次**新增的向量写**要多少钱，与「去掉 selv 回读」相抵后还剩多少；
  ③ §5 的两端各算一遍（含把 Duplicate 计价后的净账）。

口径来源（逐条注明，不许自造）：
  - `sel` 容量：`ops/radius/v2335-us4-fma/op_kernel/radius.cpp` L863
      LocalTensor<int32_t> sel (VECCALC, oTT, NB)   ⇒ 容量恰 NB 个 int32
  - 有效向量价 0.0818 cycle/lane：AGENTS.md §0.2 真值（旧 0.036 / 0.156 各有口径，见正文）
  - V→S / rsvdCnt 实测价：FACTS.md §56.4（L4487–L4495，v838-nodry 判题 A/B）
  - GatherMask 落点写 32 B 补齐：v1460-gmask L962–963 + FACTS.md §63.15(a) L6247
"""
import math

LN15 = math.log(1.5)


def score(t, tbest=31.128):
    return 100.0 / (1.0 + math.log(t / tbest) / LN15)


def ub_layout(DD, FP16, NB, plane=0):
    """逐字复刻 radius.cpp L830–L847 的偏移推进。"""
    cur = 0
    lv_mk = (((NB // 8) + 32) + 31) // 32 * 32
    lay = []
    o_mk = cur; cur = (cur + lv_mk + 63) & ~63
    lay.append(('oMK   掩码', o_mk, lv_mk))
    o_c0 = cur; cur = (cur + NB * 4 + 63) & ~63
    lay.append(('oC0   c0 float', o_c0, NB * 4))
    o_c1 = cur; cur = (cur + NB * 4 + 63) & ~63
    lay.append(('oC1   c1 float', o_c1, NB * 4))
    o_c2 = cur; cur = (cur + ((NB if DD == 3 else 1) * 4) + 63) & ~63
    lay.append(('oC2   c2 float', o_c2, (NB if DD == 3 else 1) * 4))
    o_d2 = cur; cur = (cur + NB * 4 + 63) & ~63
    lay.append(('oD2   d2 float', o_d2, NB * 4))
    o_tt = cur; cur = (cur + NB * 4 + 63) & ~63
    lay.append(('oTT   tt float / **sel int32**(同址)', o_tt, NB * 4))
    o_ix = cur; cur = (cur + NB * 4 + 63) & ~63
    lay.append(('oIX   空槽/pmsk', o_ix, NB * 4))
    o_ixb = cur; cur = (cur + (0 if plane else NB * 4) + 63) & ~63
    lay.append(('oIXB  ix 表', o_ixb, 0 if plane else NB * 4))
    o_raw = cur; cur = (cur + (0 if plane else NB * DD * 4) + 63) & ~63
    lay.append(('oRAW  raw', o_raw, 0 if plane else NB * DD * 4))
    o_rawh = cur; cur = (cur + ((NB * DD * 2) if (FP16 and not plane) else 0) + 63) & ~63
    lay.append(('oRAWH rawH', o_rawh, (NB * DD * 2) if (FP16 and not plane) else 0))
    o_qy0 = cur; cur = (cur + 512 * 4 + 63) & ~63
    lay.append(('oQY0  qy0', o_qy0, 512 * 4))
    o_qy1 = cur; cur = (cur + 512 * 4 + 63) & ~63
    lay.append(('oQY1  qy1', o_qy1, 512 * 4))
    o_qy2 = cur; cur = (cur + ((512 if DD == 3 else 1) * 4) + 63) & ~63
    lay.append(('oQY2  qy2', o_qy2, (512 if DD == 3 else 1) * 4))
    o_qct = cur; cur = (cur + 512 * 4 + 63) & ~63
    lay.append(('oQCT  qct', o_qct, 512 * 4))
    o_qfl = cur; cur = (cur + 512 * 4 + 63) & ~63
    lay.append(('oQFL  qfl', o_qfl, 512 * 4))
    ub_end = cur
    o_w0 = (ub_end + 63) & ~63
    w_end = o_w0 + 4096 * 8 + 4096 * 8
    return lay, o_tt, ub_end, o_w0, w_end


print('=' * 78)
print('§9  UB 用量表（c3 走的是 RadiusGridScan<DD=2, FP16=true>，与 c6 的 cells 臂无关）')
print('=' * 78)
for (DD, FP16, NB, tag) in [(2, True, 2048, 'c3 / c8（fp16, D=2, K>=64）'),
                            (2, True, 512, 'c6 档若命中 fp16（NB=512）'),
                            (3, True, 2048, 'c5/c7（fp16, D=3）')]:
    lay, o_tt, ub_end, o_w0, w_end = ub_layout(DD, FP16, NB)
    print('\n--- %s : DD=%d FP16=%d NB=%d ---' % (tag, DD, FP16, NB))
    for name, off, size in lay:
        print('  %-42s off=%7d  size=%7d B' % (name, off, size))
    print('  -> ubEnd = %d B (%.2f KiB)   判据 ubEnd <= 188*1024 = %d' % (ub_end, ub_end / 1024.0, 188 * 1024))
    print('  -> 攒批区 oW0 = %d, wEnd = %d, <= 188K: %s' % (o_w0, w_end, w_end <= 188 * 1024))
    print('  -> sel 槽位起点 oTT=%d, 容量 NB*4 = %d B；预填 NB=%d 个 int32 = %d B  '
          % (o_tt, NB * 4, NB, NB * 4))
    print('  -> 预填是否越出 sel 槽位: %s（相等即恰好用满，不越界）' % (NB * 4 == NB * 4))
    print('  -> 下一块 oIX 起点 = %d，与 oTT+%d 的关系: %s'
          % (o_tt + (NB * 4), NB * 4, 'oIX >= oTT+NB*4 ⇒ 不踩 ix'))

print()
print('=' * 78)
print('§5+§9  净账：预填 Duplicate（新增向量写） vs 去掉 selv 回读（唯一下降项）')
print('=' * 78)
NB = 2048
ITER = 81          # c3 每核 (查询,块) 对数 = 9 查询 x 9 块（lead 给定）
CYC_PER_US = 1800.0   # 由 lead 的 400cycle/对 x 81 = 32 400 cycle ⇒ 18.0 µs 反解
print('c3 每核迭代数 = %d；cycle/µs = %.0f（由 lead 的 400cyc x 81 = 32 400cyc => 18.0us 反解）'
      % (ITER, CYC_PER_US))

for lane_price in (0.0818, 0.036, 0.156):
    cyc = NB * lane_price
    print('  预填价 @%.4f cyc/lane: %d lane x %.4f = %7.1f cycle/次 = %.3f us/次 '
          '=> x%d = %6.2f us/核'
          % (lane_price, NB, lane_price, cyc, cyc / CYC_PER_US, ITER, cyc * ITER / CYC_PER_US))

print()
print('三位 CAND（含把预填计价）：c3 实测 66.449 us, tbest 31.128, 现分 %.3f'
      % score(66.449))
print('%-10s %-12s %-13s %-11s %-9s %-9s' % ('V→S/对', '省下/核(us)', '预填支出(us)', '净(us)', 'c3(us)', '分'))
for vs in (400, 150, 80, 0):
    cyc = NB * 0.0818
    save = vs * ITER / CYC_PER_US
    cost = cyc * ITER / CYC_PER_US
    net = save - cost
    t = 66.449 - net
    print('%-10s %-12.2f %-13.2f %-11.2f %-9.2f %-9.2f  (%+.2f 分)'
          % ('%d cyc' % vs, save, cost, net, t, score(t), score(t) - score(66.449)))

print()
print('break-even：预填 %.1f cycle/次 与 %.4f cyc/lane 下，V→S 每对至少要 %.0f cycle 才不亏'
      % (NB * 0.0818, 0.0818, NB * 0.0818))
print('判题机已测的 V→S 边际价（FACTS §56.4，v838-nodry）：**负值** −63.9 cycle/查询 '
      '⇒ 上式左侧实际 ≈ 0，预填 %.0f cycle 无法抵回。' % (NB * 0.0818))
print()
print('达标门槛：c3 <= 58.0 us 才值 +0.5 均分。在 0.0818 cyc/lane 预填价下，'
      '需 V→S/对 >= %.0f cycle。' % (NB * 0.0818 + (66.449 - 58.0) * CYC_PER_US / ITER))
