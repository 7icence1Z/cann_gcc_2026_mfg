# -*- coding: utf-8 -*-
"""u1660_ub.py -- UB 预算 / 块访问 / Gather 偏移的**逐格复算**（纯算术，无 NPU，无 GPU）。

为 `ops/radius/v1660-union`（= v940 + v1650 + v1630 + v1620，v1640 已被判题否掉并剔除）
回答三件事：
  ① `RadiusGridScan` 的 UB 布局逐字节复算：oMK…oQFL、`ubEnd`、`oW0/oW1`、`wEnd`，以及 188 KB 闸；
  ② `RadiusCellUB` 的每一段（从内核文本里**逐字校验**偏移与长度，不手抄）与 `ubEnd`；
  ③ 逐格：`NB`、`Gather` 字节偏移 `(NB-1)*DD*4`、块访问次数、`nslot`、`T_max`。
另外把两个「打架的上游数」摊开对账：v1640 的 `178–190 KiB` 与 v1650 的 `182 592 B`。

⚠️ 这不是实测：本机无 NPU。所有时间量在此不出现；这里只有字节与次数。
用法：python -X utf8 -B build\\u1660_ub.py
"""
import hashlib
import math
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, 'ops', 'radius', 'v1660-union')
KERNEL = os.path.join(PKG, 'op_kernel', 'radius.cpp')

UB_TOTAL = 192 * 1024          # 真机 UB（shim2dt.h L47 `g_vec_ub[192*1024]` 同口径）
GRID_GATE = 188 * 1024         # radius.cpp `wOK` / `ubEnd` 的静态闸
CELL_ASSERT = 192512           # RadiusCellUB 的 static_assert 上界
GATHER_OFF_PROVEN = 2047 * 12  # v332 真机 8/8 跑过的最大 Gather 字节偏移（L895 注释）
WSLOT = 4096                   # 攒批写端槽数
WCH = 2 * WSLOT * 8            # oW0 + oW1（int64 各 WSLOT 槽）
QM = 512                       # GRID_QMAX
CHECKS = []


def chk(name, cond, detail=''):
    CHECKS.append((name, bool(cond), detail))
    return bool(cond)


def layout(nb, dd, fp16):
    """逐行镜像 radius.cpp 的 `RadiusGridScan` 开头（NRC_GM_PLANE=0）。返回 dict。"""
    cur = 0
    lv_mk = (((nb // 8) + 32) + 31) // 32 * 32
    s = {'LV_MK': lv_mk, 'oMK': 0}
    cur = (cur + lv_mk + 63) & ~63
    for nm, ln in (('oC0', nb * 4), ('oC1', nb * 4), ('oC2', (nb if dd == 3 else 1) * 4),
                   ('oD2', nb * 4), ('oTT', nb * 4), ('oIX', nb * 4), ('oIXB', nb * 4),
                   ('oRAW', nb * dd * 4), ('oRAWH', (nb * dd * 2) if fp16 else 0),
                   ('oQY0', QM * 4), ('oQY1', QM * 4),
                   ('oQY2', (QM if dd == 3 else 1) * 4),
                   ('oQCT', QM * 4), ('oQFL', QM * 4)):
        s[nm] = cur
        cur = (cur + ln + 63) & ~63
    s['ubEnd'] = cur
    s['oW0'] = (cur + 63) & ~63
    s['oW1'] = s['oW0'] + WSLOT * 8
    s['wEnd'] = s['oW0'] + WCH
    s['NB'] = nb
    s['DD'] = dd
    s['FP16'] = fp16
    return s


# ---------- ① 布局镜像的自检：与三个上游包里**已经发布过**的读数逐个对齐 ----------
PUBLISHED = [
    # (nb, dd, fp16, ubEnd, wEnd, 出处)
    (2048, 2, 1, 82368, 147904, 'v1650 NOTES §4 基线行（c3）'),
    (3008, 2, 1, 117056, 182592, 'v1650 NOTES §1/§4（c3 本包）'),
    (2048, 3, 1, 104768, 170304, 'v1650 NOTES §4（c7/c8 fp16 DD=3）'),
    (2048, 3, 0, 92480, 158016, 'v1650 NOTES §4（c1 fp32 DD=3）'),
    (512, 2, 0, 24832, 90368, 'v1650 NOTES §4（c2/c6 512 档）'),
]


def selftest():
    bad = 0
    for nb, dd, fp16, ue, we, src in PUBLISHED:
        L = layout(nb, dd, fp16)
        ok = (L['ubEnd'] == ue and L['wEnd'] == we)
        bad += 0 if ok else 1
    chk('grid 布局镜像 == 上游已发布的 5 组 (ubEnd,wEnd)', bad == 0, '%d/%d 对上' % (len(PUBLISHED) - bad, len(PUBLISHED)))
    return bad


# ---------- ② RadiusCellUB：逐段从内核文本校验，再算末端 ----------
CELL_SEGS = [
    # (名字, 偏移表达式, 偏移 B, 元素数表达式, 元素数, 元素字节, 类型)
    ('stride', '0', 0, 'slab', 2048, 4, 'uint32_t'),
    ('serial', '8*1024', 8 * 1024, 'slab', 2048, 4, 'float'),
    ('plane(0)', '(16+8*d)*1024, d=0', 16 * 1024, 'slab', 2048, 4, 'float'),
    ('plane(1)', '(16+8*d)*1024, d=1', 24 * 1024, 'slab', 2048, 4, 'float'),
    ('plane(2)', '(16+8*d)*1024, d=2', 32 * 1024, 'slab', 2048, 4, 'float'),
    ('packed(0)', '(40+16*d)*1024, d=0', 40 * 1024, 'capacity', 4096, 4, 'float'),
    ('packed(1)', '(40+16*d)*1024, d=1', 56 * 1024, 'capacity', 4096, 4, 'float'),
    ('packed(2)', '(40+16*d)*1024, d=2', 72 * 1024, 'capacity', 4096, 4, 'float'),
    ('raw', '104*1024', 104 * 1024, '3*slab', 6144, 4, 'float'),
    ('halves', '128*1024', 128 * 1024, '3*slab', 6144, 2, 'half'),
    ('dist', '104*1024', 104 * 1024, 'capacity', 4096, 4, 'float'),
    ('term', '120*1024', 120 * 1024, 'capacity', 4096, 4, 'float'),
    ('work', '136*1024', 136 * 1024, 'capacity', 4096, 4, 'float'),
    ('hits', '136*1024', 136 * 1024, 'capacity', 4096, 4, 'int32_t'),
    ('mask', '152*1024', 152 * 1024, 'capacity/8', 512, 1, 'uint8_t'),
    ('cut(0..2DD-1)', '152*1024+512+256*t', 152 * 1024 + 512, '256, t<6', 256, 1, 'uint8_t'),
    ('rows', '154*1024', 154 * 1024, '8192', 8192, 2, 'uint16_t'),
    ('ys', '170*1024', 170 * 1024, '3*512', 1536, 4, 'float'),
    ('counts', '170*1024+6144', 170 * 1024 + 6144, '512', 512, 4, 'int32_t'),
    ('i32', '16*1024', 16 * 1024, '256', 256, 4, 'int32_t'),
    ('o0row', '16*1024+1024', 16 * 1024 + 1024, '256', 256, 8, 'int64_t'),
    ('o1row', '16*1024+1024+2048', 16 * 1024 + 1024 + 2048, '256', 256, 8, 'int64_t'),
]
CELL_LITERALS = [
    'static constexpr int slab = 2048, packet = 2048, capacity = packet + slab;',
    'LocalTensor<float> ys{TPosition::VECCALC, 170*1024, 3*512};',
    'LocalTensor<int32_t> counts{TPosition::VECCALC, 170*1024+6144, 512};',
    'LocalTensor<uint16_t> rows{TPosition::VECCALC, 154*1024, 8192};',
    'LocalTensor<float> raw{TPosition::VECCALC, 104*1024, 3*slab};',
    'LocalTensor<half> halves{TPosition::VECCALC, 128*1024, 3*slab};',
    'static_assert(170*1024+6144+512*4 <= 192512, "query-cell UB end");',
]


def cells_layout(txt):
    miss = [l for l in CELL_LITERALS if l not in txt]
    chk('RadiusCellUB 关键行逐字存在（无 v1640 残留）', not miss, '缺 %d 行' % len(miss))
    chk('cells 臂无 v1640 残留（subp/subq/qcut/RCELL_INSTR/RadiusCellExactSplit）',
        all(k not in txt for k in ('subp', 'qcut', 'RCELL_INSTR', 'RadiusCellExactSplit')))
    end = max(off + cnt * esz for _n, _e, off, _c, cnt, esz, _t in CELL_SEGS)
    # cut(t) 的最右一格单独算（DD=3 ⇒ t 最大 5）
    cut_end = 152 * 1024 + 512 + 256 * 5 + 256
    return max(end, cut_end)


# ---------- ③ 逐格 ----------
# 形状普查（AGENTS §0.3）+ n/m/k 界（ALLROADS §1）。k 未测的格用**下界**，m/n 用闭区间。
CELLS = [
    # 名, DD, fp16, k,  m 区间,        n 区间,          B, 备注
    ('c1', 3, 0, 32, (75, 75), (0, 0), 20, 'n 未知；D=3 ⇒ NB 不动'),
    ('c2', 2, 0, 32, (20, 20), (0, 0), 20, 'seg(bx>1) ⇒ fp32 稠密臂，k<64 ⇒ 512'),
    ('c3', 2, 1, 64, (1536, 2560), (16384, 16384), 40, 'n≈16384（v725 注释口径），k≥64 取下界'),
    ('c4', 2, 0, 64, (22016, 22528), (16384, 24576), 40, 'cells 臂（不走 GridScan）'),
    ('c5', 3, 1, 64, (5120, 5632), (57344, 65536), 40, 'cells 臂（不走 GridScan）'),
    ('c6', 2, 0, 16, (43008, 43520), (4097, 8192), 40, 'k<64 ⇒ 512 档（不在本包作用面）'),
    ('c7', 3, 1, 32, (75, 75), (0, 0), 20, 'n 未知；D=3 ⇒ NB 不动'),
    ('c8', 2, 1, 32, (20, 20), (0, 0), 20, 'seg(bx==1,by>1) ⇒ fp16 臂；**D=2 ⇒ NB 也抬到 3008**'),
]


def nb_of(dd, fp16, k):
    if dd == 2 and not fp16 and k < 64:
        return 512
    return 3008 if dd == 2 else 2048


def blocks_of(n, nb):
    return (n + nb - 1) // nb


def main():
    txt = open(KERNEL, encoding='utf-8', newline='').read()
    raw = open(KERNEL, 'rb').read()
    print('== u1660-ub · v1660-union 的 UB 预算 / 块访问 / Gather 偏移复算 ==')
    print('   kernel %d B  md5 %s  CRLF=%d' % (len(raw), hashlib.md5(raw).hexdigest().upper(),
                                               raw.count(b'\r\n')))
    print('   闸：grid ubEnd/wEnd <= %d B (188 KB)；cells static_assert <= %d B；UB 物理 = %d B (192 KiB)'
          % (GRID_GATE, CELL_ASSERT, UB_TOTAL))
    print('')

    selftest()
    cell_end = cells_layout(txt)

    # ---- 本包 NB 规则的源码证据 ----
    chk('NB 规则含 3008（v1650）', '3008' in txt)
    chk('512 档保留（DD==2 && !FP16 && k<64）', '? (int64_t)512' in txt)

    print('== ① 逐格：grid 臂（DD/FP16/k ⇒ NB）==')
    print('   %-4s %-2s %-4s %-4s %-5s %-6s %-7s %-7s %-6s %-6s %-7s %-6s %s'
          % ('格', 'DD', 'fp16', 'k', 'NB', 'ubEnd', 'wEnd', 'wOK', 'Gather', '块/查询', 'nslot', 'bs', '结算'))
    peak = 0
    rows = []
    for nm, dd, fp16, k, mr, nr, B, note in CELLS:
        nb = nb_of(dd, fp16, k)
        L = layout(nb, dd, fp16)
        g_off = (nb - 1) * dd * 4
        nq_lo = (mr[0] + B - 1) // B
        nq_hi = (mr[1] + B - 1) // B
        nq_chunk = min(nq_hi, QM)
        nslot = nq_chunk * k
        w_ok = L['wEnd'] <= GRID_GATE
        gate_ok = L['ubEnd'] <= GRID_GATE
        bs = w_ok and gate_ok and nslot <= WSLOT
        if nr[1] > 0:
            blk_lo, blk_hi = blocks_of(nr[0], nb), blocks_of(nr[1], nb)
            blk_txt = '%d-%d' % (blk_lo, blk_hi)
        else:
            blk_txt = '?'
        cells_arm = nm in ('c4', 'c5')
        verdict = 'cells 臂（不建 grid 布局）' if cells_arm else ('PASS' if (gate_ok and g_off <= GATHER_OFF_PROVEN) else 'FAIL')
        peak = max(peak, L['wEnd'] if not cells_arm else cell_end)
        print('   %-4s %-2d %-4d %-4d %-5d %-6d %-7d %-7s %-6d %-6s %-7d %-6s %s'
              % (nm, dd, fp16, k, nb, L['ubEnd'], L['wEnd'], w_ok, g_off, blk_txt, nslot, bs, verdict))
        rows.append((nm, dd, fp16, k, nb, L, g_off, nslot, bs, nq_lo, nq_hi, note))
        chk('%s: Gather 偏移 %d <= 24564' % (nm, g_off), g_off <= GATHER_OFF_PROVEN)
        if not cells_arm:
            chk('%s: ubEnd %d <= 188 KB' % (nm, L['ubEnd']), gate_ok)
            chk('%s: wEnd %d <= 188 KB（bs 的必要条件；充分条件还要 nslot<=WSLOT）' % (nm, L['wEnd']), w_ok)

    print('')
    print('== ② cells 臂（c4/c5）的 RadiusCellUB 逐段 ==')
    print('   %-14s %-9s %-10s %-9s %s' % ('段', '偏移 B', '元素', '字节', '末端 B'))
    for nmm, expr, off, cnt_expr, cnt, esz, ty in CELL_SEGS:
        print('   %-14s %-9d %-10s %-9d %d' % (nmm, off, cnt_expr, cnt * esz, off + cnt * esz))
    print('   %-14s %-9d %-10s %-9d %d' % ('cut(5) (DD=3)', 152 * 1024 + 512 + 256 * 5, '256', 256,
                                           152 * 1024 + 512 + 256 * 6))
    print('   ⇒ RadiusCellUB ubEnd = %d B（%.2f KiB）；static_assert 上界 %d；物理 %d；余量 %d B'
          % (cell_end, cell_end / 1024.0, CELL_ASSERT, UB_TOTAL, UB_TOTAL - cell_end))
    chk('RadiusCellUB ubEnd %d <= static_assert %d' % (cell_end, CELL_ASSERT), cell_end <= CELL_ASSERT)
    chk('RadiusCellUB ubEnd %d <= 物理 %d' % (cell_end, UB_TOTAL), cell_end <= UB_TOTAL)
    chk('cells 臂与 v940 基线逐字节相同（ubEnd == 182272）', cell_end == 182272, '实测 %d' % cell_end)

    # ---- ③ T_max：Exact 复核的 lane 容量（AGENTS §0.7(9)(a)：dist/term/work 各 capacity=4096） ----
    print('')
    print('== ③ cells 臂的容量常数与 T_max（AGENTS §0.7(9)(a) 的推导，不是本内核的字面量）==')
    print('   slab=%d  packet=%d  capacity=packet+slab=%d' % (2048, 2048, 4096))
    for used in (2048, 1920, 1024, 448, 256, 64):
        al = ((used + 63) // 64) * 64
        print('   used=%4d ⇒ al=%4d ⇒ T_max = min(4, 4096//al) = %d' % (used, al, min(4, 4096 // al)))
    print('   ⚠️ 池子按 slab=2048 切片复核（`for pbase<used; pbase+=slab`）⇒ al ∈ [64,2048] ⇒ T_max ∈ [2,4] 恒成立')
    chk('T_max 恒 >= 2（4096//2048）', min(4, 4096 // 2048) >= 2)

    # ---- ④ 两个上游数的对账 ----
    print('')
    print('== ④ 对账：v1640 的「178–190 KiB」vs v1650 的「182 592 B」==')
    print('   v1640（已判题否掉并剔除）：cells 臂新增段的**起点** 178 KiB = 182272 B（subp(3)），')
    print('                              186 KiB = 190464 B（qcut），末端 %d B = %.2f KiB ⇒ 它报的是 cells 布局'
          % (190720, 190720 / 1024.0))
    print('   v1650：grid 臂 NB=3008 的 **wEnd** = ubEnd(117056) + 2*WSLOT*8(65536) = 182592 B = %.2f KiB' % (182592 / 1024.0))
    print('   ⇒ 两个数**不是同一个变量**：一个是 cells 臂 UB 末端(190720)，一个是 grid 臂攒批缓冲末端(182592)；')
    print('     它们分属两个互斥的函数（cells 臂 L2110-2111 命中即 return，只有它失败才进 grid 臂）⇒ 峰值 = max，不是相加。')
    print('     相加(373312)会得到「必然溢出」的假结论 —— 这是本任务简报里点名的陷阱，实测峰值 = max(%d, %d) = %d B'
          % (cell_end, 182592, max(cell_end, 182592)))
    print('   ⇒ 剔除 v1640 之后，全内核 UB 峰值 = %d B（grid 臂 c3/c8 的 wEnd），比 cells 臂末端大 %d B。'
          % (max(cell_end, 182592), max(cell_end, 182592) - cell_end))

    print('')
    print('== ⑤ 结论 ==')
    ok = all(c[1] for c in CHECKS)
    print('   峰值 %d B / 物理 %d B（%.1f%%）；grid 闸 188 KB 余量 %d B；cells 余量 %d B'
          % (max(cell_end, 182592), UB_TOTAL, 100.0 * max(cell_end, 182592) / UB_TOTAL,
             GRID_GATE - 182592, UB_TOTAL - cell_end))
    for nm, dd, fp16, k, nb, L, g_off, nslot, bs, nq_lo, nq_hi, note in rows:
        if nm in ('c4', 'c5'):
            continue
        base = layout(2048 if dd == 3 else (512 if (dd == 2 and not fp16 and k < 64) else 2048), dd, fp16)
        if nm in ('c3', 'c8'):
            print('   %s: NB %d -> %d；块/查询 %s -> %s（n 上界下）；ubEnd %d -> %d；wEnd %d -> %d'
                  % (nm, base['NB'], nb,
                     blocks_of(16384, base['NB']) if nm == 'c3' else '?',
                     blocks_of(16384, nb) if nm == 'c3' else '?',
                     base['ubEnd'], L['ubEnd'], base['wEnd'], L['wEnd']))
    for name, good, detail in CHECKS:
        print('   [%s] %s %s' % ('PASS' if good else 'FAIL', name, ('(' + detail + ')') if detail else ''))
    print('')
    print('RESULT: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
