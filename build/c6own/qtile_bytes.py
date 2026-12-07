# -*- coding: utf-8 -*-
"""Tile4 的 UB 字节账 + 查询打包可行性（每个数都能复算）。

用法：python -B build/c6own/qtile_bytes.py

所有尺寸取自 `ops/radius/v2335-us4-fma/op_kernel/radius.cpp`：
  L1306-1344  Tile4 的 UB 布局（`cur` 累加，64 B 对齐）
  L1325-1342  命中池 / 位掩码 / 整行装配暂存的尾部（WSLOT4 = 2048, PST = 32*nblk, MST, SEQB）
UB 预算：188 KiB = 192 512 B（L1330/L1344 的硬门）
"""

UB = 192512          # 188 KiB，L1330/L1344 的硬门
NB = 2048
AL = 64


def up(x):
    return (x + AL - 1) // AL * AL


def layout(dd=2, fp16=False, n=1960, kk=32):
    cur = 0
    nwtot = dd * NB // 32
    o_mkp = cur; cur = up(cur + 2 * nwtot * 4)
    o_ix = cur;  cur = up(cur + NB * 4)
    o_raw = cur; cur = up(cur + NB * dd * 4)
    o_rawh = cur; cur = up(cur + (NB * dd * 2 if fp16 else 0))
    o_c0 = cur;  cur = up(cur + NB * 4)
    o_c1 = cur;  cur = up(cur + NB * 4)
    o_c0h = cur; cur = up(cur + (NB * 2 if fp16 else 0))
    o_c1h = cur; cur = up(cur + (NB * 2 if fp16 else 0))
    o_d2b = cur; cur = up(cur + 2 * NB * 4)
    o_ttb = cur; cur = up(cur + 2 * NB * 4)
    o_sel = cur; cur = up(cur + 2 * NB * 4)
    o_mk4 = cur; cur = up(cur + 576)
    o_qy0 = cur; cur = up(cur + 32 * 4)
    o_qy1 = cur; cur = up(cur + 32 * 4)
    ub_end = cur

    nblk = (n + NB - 1) // NB
    PST = 32 * nblk
    MST = (4 * nblk + 31) & ~31
    SEQB = 2 * PST * 4
    WSLOT4 = 2048
    qchunk = min(NB // kk, 32)

    tail_cap = UB - 2 * WSLOT4 * 8 - ub_end
    per_q = PST * 4 + MST
    pcq = (tail_cap - SEQB) // per_q
    qchunk = min(qchunk, pcq)

    o_seq = up(ub_end)
    o_jm = up(o_seq + SEQB)
    o_pool = up(o_jm + qchunk * MST)
    o_w0 = up(o_pool + qchunk * PST * 4)
    o_w1 = o_w0 + WSLOT4 * 8
    w_end = o_w1 + WSLOT4 * 8

    parts = [
        ('pmsk  解交错掩码', o_mkp, 2 * nwtot * 4),
        ('ix    下标表',   o_ix,  NB * 4),
        ('raw   x 点块',   o_raw, NB * dd * 4),
        ('rawH  x 点块16', o_rawh, NB * dd * 2 if fp16 else 0),
        ('c0/c1 平面',     o_c0, 2 * NB * 4),
        ('c0h/c1h',        o_c0h, 2 * NB * 2 if fp16 else 0),
        ('d2b   距离',     o_d2b, 2 * NB * 4),
        ('ttb   暂存',     o_ttb, 2 * NB * 4),
        ('sel   选择',     o_sel, 2 * NB * 4),
        ('mk4/qy0/qy1',    o_mk4, 576 + 2 * 128),
        ('seq/jm/poolc',   o_seq, (o_w0 - o_seq)),
        ('oW0/oW1 行写',   o_w0, 2 * WSLOT4 * 8),
    ]
    return dict(parts=parts, ub_end=ub_end, w_end=w_end, free=UB - w_end,
                nblk=nblk, PST=PST, MST=MST, SEQB=SEQB, qchunk=qchunk,
                x_bytes=NB * dd * (2 if fp16 else 4))


def main():
    print('=' * 100)
    print('Tile4 UB 布局（c6 判题形状：DD=2, fp32, n=1960, kk=32, NB=2048）')
    print('=' * 100)
    lay = layout()
    for name, off, size in lay['parts']:
        print('  %-16s off=%7d  size=%7d B  (%6.1f KB)' % (name, off, size, size / 1024.0))
    print('  ---- ubEnd(固定段) = %d B = %.1f KB' % (lay['ub_end'], lay['ub_end'] / 1024.0))
    print('  ---- wEnd(总占)    = %d B = %.1f KB   余量 = %d B = %.1f KB'
          % (lay['w_end'], lay['w_end'] / 1024.0, lay['free'], lay['free'] / 1024.0))
    print('  nblk=%d  PST=%d  MST=%d  SEQB=%d  qchunk=%d' %
          (lay['nblk'], lay['PST'], lay['MST'], lay['SEQB'], lay['qchunk']))
    print()

    print('=' * 100)
    print('查询打包 P 条的字节账：x 必须按 P 份复制（向量通道没有 lane 广播）')
    print('=' * 100)
    print('  %-4s %10s %10s %10s %10s %8s' %
          ('P', 'x 复制', 'dist 复制', '额外合计', '总占', '装得下'))
    x1 = lay['x_bytes']
    d1 = 2 * NB * 4
    for P in (1, 2, 4, 8):
        xp = P * x1
        dp = P * d1
        extra = (xp - x1) + (dp - d1)
        tot = lay['w_end'] + extra
        print('  %-4d %9.1fK %9.1fK %9.1fK %9.1fK   %s'
              % (P, xp / 1024.0, dp / 1024.0, extra / 1024.0, tot / 1024.0,
                 'YES' if tot <= UB else 'NO (>%.1fK)' % (UB / 1024.0)))
    print()
    print('  ⚠️ 这只是"装得下"，还没问"有没有用"：见下面的 lane 帐。')
    print()
    print('=' * 100)
    print('lane 帐：一个查询已经占满通道的多少')
    print('=' * 100)
    n = 1960
    print('  n=%d / 通道宽 %d = %.1f %%   ⇒ 单查询已用掉 %.1f %%，剩 %d lane = %.1f %%'
          % (n, NB, 100.0 * n / NB, 100.0 * n / NB, NB - n, 100.0 * (NB - n) / NB))
    print('  打包 P 条需要 P*n lane，而一条向量 op 只有 %d lane ⇒ 必须切 ceil(P*n/2048) 条 op：' % NB)
    for P in (1, 2, 4, 8):
        ops = -(-P * n // NB)
        print('    P=%d  P*n=%6d lane  需 %d 条 op   打包前需 %d 条 ⇒ 省 %d 条'
              % (P, P * n, ops, P, P - ops))
    print('  ⇒ P>=2 时一条也省不下（1960 > 2048/2 = 1024）。')
    print()
    print('=' * 100)
    print('c3 的帧价（用于把 c3 的标量 cycle 折成 %）')
    print('=' * 100)
    ns_q_c6, cyc_q_c6 = 490.0, 811.0
    ghz = cyc_q_c6 / ns_q_c6          # cycle/ns
    print('  c6: 490 ns/查询 ↔ 811 cycle/查询 ⇒ %.3f cycle/ns（%.3f GHz 等价）' % (ghz, ghz))
    c3_us, c3_qpc = 63.763, 346.0 / 40.0
    frame_c3 = c3_us * 1000.0 * ghz / 1.0      # 每核总 cycle（因为 us 是整格时间，每核跑 c3_qpc 条）
    print('  c3: 判题 63.763 us，每核 %.2f 条查询 ⇒ 每核帧 = %.0f cycle' % (c3_qpc, frame_c3))
    print('  （依赖：① 63.763us 是基线 c3 判题读数 ② cycle/ns 由 c6 反解）')
    for lbl, cyc in (('get 8 833 次', 8833 / 40.0 * 7.4),
                     ('set 48 943 次', 48943 / 40.0 * 7.4),
                     ('其中建表 s1 40 960 次', 40960 / 40.0 * 7.4),
                     ('合计 57 776 次', (8833 + 48943) / 40.0 * 7.4)):
        print('  %-22s = %8.0f cycle/核 = %5.2f %% 的 c3 帧' % (lbl, cyc, 100.0 * cyc / frame_c3))


if __name__ == '__main__':
    main()
