# -*- coding: utf-8 -*-
"""把 q1probe_run.py 的计数按审计价换成 ⑥（每查询 cycle）并代入 §5 Q1 公式。
用法: python -X utf8 -B build/q1probe_calc.py
"""
import io
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- 审计题头价（REPORT.md §页首 / 任务口径）----
P_DMA = 73.0      # GM 标量 / 一次 DMA 发射
P_LANE = 0.036    # 普通 V 指令每 lane
P_GM = 1.19       # GatherMask / Gather 每 lane
P_BAR = 1.04      # PipeBarrier<PIPE_V>
P_UB = 7.4        # UB 标量访问
P_SYNC = 800.0    # SyncAll（未标定，§8 第 3 条）

ROW_B = 64        # k=17, rst=24, qa=4 ⇒ rowB=64

# 实测（q1probe_out/probe_raw.txt，m=43264 k=17 stg）
CASES = {
    43264: dict(nq=1081.6, it=17, sync=3, dd=1, gst=17, gm=17, gm_lane=26112,
                cast=17, cast_lane=18496, o1=17, o1_b=5883904, gst_b=4153344),
    43008: dict(nq=1075.2, it=17, sync=3, dd=1, gst=17, gm=17, gm_lane=26112,
                cast=17, cast_lane=18496, o1=17, o1_b=5849088, gst_b=4128768),
    20480: dict(nq=512.0, it=8, sync=3, dd=1, gst=8, gm=8, gm_lane=12288,
                cast=8, cast_lane=8704, o1=8, o1_b=2785280, gst_b=1966080),
    12288: dict(nq=307.2, it=5, sync=3, dd=1, gst=5, gm=5, gm_lane=7680,
                cast=5, cast_lane=5440, o1=5, o1_b=1671168, gst_b=1179648),
}


def stage6(m, gm_price, setup, sync=P_SYNC):
    c = CASES[m]
    nq = c['nq']
    # 掩码图案：p<96 的标量循环 + 48 次 SetValue（一次性，按核摊）
    setup_cyc = (96 * 2 + 48) * P_UB * setup
    loop_bar = c['it'] * 3 * P_BAR          # PIPE_ALL + PIPE_V + PIPE_V 每批
    out_bar = 4 * P_BAR + 2 * P_BAR
    sync_cyc = c['sync'] * sync
    dma = (c['dd'] + c['gst'] + c['o1']) * P_DMA
    gmask = c['gm_lane'] * gm_price
    cast = c['cast'] * P_DMA + c['cast_lane'] * P_LANE
    ctrl = c['it'] * 6 * P_UB               # tb/nb/循环控制等
    tot = (sync_cyc + dma + gmask + cast + setup_cyc + loop_bar + out_bar + ctrl)
    return tot / nq, dict(sync=sync_cyc / nq, dma=dma / nq, gmask=gmask / nq,
                          cast=cast / nq, setup=setup_cyc / nq,
                          bar=(loop_bar + out_bar) / nq, ctrl=ctrl / nq, tot=tot / nq)


def score(t):
    return 100.0 / (1.0 + math.log(t / 31.061) / 0.405465)


def q1(six, newcost):
    step1 = 73.0 + six - newcost
    final = 640.0 - step1 - 60.0 - 87.0
    us = 178.0 * final / 640.0
    return step1, final, us, 178.0 / us, score(us)


def main():
    print('基准: c6 640 c/q = 178.0 µs, tbest 31.061, 现分 %.2f' % score(178.0))
    print()
    print('=== ⑥ 逐项（c/q，m=43264 nq=1081.6）===')
    s6, d = stage6(43264, P_GM, 1.0)
    for k in ('sync', 'gst', 'gm', 'cast', 'dma', 'setup', 'bar', 'ctrl'):
        pass
    print('  sync(3)      %6.2f  (800/次, 未标定)' % d['sync'])
    print('  GatherMask   %6.2f  (1.19/lane × 24 lane/q)' % d['gmask'])
    print('  Cast         %6.2f  (73+0.036·lane)' % d['cast'])
    print('  DMA(gST/dd/O1) %4.2f' % d['dma'])
    print('  图案SetValue %6.2f' % d['setup'])
    print('  Barrier/ctrl %6.2f' % (d['bar'] + d['ctrl']))
    print('  合计 ⑥ = %.2f c/q' % d['tot'])
    print()
    print('=== m 敏感 + 三种 GatherMask 读法 ===')
    for gm, gp in ((P_GM, '1.19/lane'), (0.036, '0.036/lane'), (0.0, 'flat 80/批')):
        for m in (43264, 43008, 20480, 12288):
            tot, _ = stage6(m, gm if gm else 0.0, 1.0)
            if gm == 0.0:
                tot = tot - CASES[m]['gm'] * 0.0 + CASES[m]['gm'] * 80.0 / CASES[m]['nq']
            print('  %-11s m=%-6d ⑥=%5.1f' % (gp, m, tot))
    print()
    print('=== Q1（§5 公式；640−step1−60−87）===')
    for m in (43008, 43264, 20480, 12288):
        six, _ = stage6(m, P_GM, 1.0)
        for nc, tag in ((56.0, '新写=56 c/q(审计原文)'), (14.0, '新写=56/4=14 c/q')):
            st, fin, us, q, sc = q1(six, nc)
            print('  m=%-6d ⑥=%5.1f %-22s step1=%5.1f final=%5.1f µs=%6.1f Q1=%.3f 分=%.2f (Δ%+.2f)'
                  % (m, six, tag, st, fin, us, q, sc, sc - score(178.0)))
    print()
    print('=== 2.55× 需要什么 ===')
    st, fin, us, q, sc = q1(226.0, 56.0)
    print('  审计假设 ⑥=226 ⇒ Q1=%.3f；本机实测 ⑥=%.1f（差 %.1f×）' % (q, stage6(43264, P_GM, 1.0)[0], 226.0 / stage6(43264, P_GM, 1.0)[0]))
    for sy in (800, 3000, 10000, 30000):
        tot, _ = stage6(43264, P_GM, 1.0, sync=sy)
        print('  SyncAll=%5d ⇒ ⑥=%5.1f ⇒ Q1=%.3f' % (sy, tot, q1(tot, 56.0)[3]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
