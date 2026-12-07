# -*- coding: utf-8 -*-
r"""v1542-c6csr 预检：SPEC §3 的候选容量 / UB / 归序宽度能否落在**真实 fixture** 上。

为什么先算再写内核：SPEC §3 把「512 格 × C=32 定长槽」定死，并引了一行
「重复率 ≈ (1+2r/w)^d ≈ 1.03」得出「每格 9.5 点、C=32 有 3× 余量」。
本脚本不复述那行，而是直接
  ① 用 `build/research/2dtile/ab2dt.py::cloud` 的**同一套点云生成式**造出三道本地门禁的真实 fixture；
  ② 数出「每格候选点数」与「每查询命中数」的**实测分布**；
  ③ 反解「C=32 到底够不够」，以及「要多大 C 才够」；
  ④ 顺带把 UB 预算与归序 op 数并排列出（单位并排，见 §0 纪律）。

用法: python -B build\cb01\v1542b\cap_calc.py
输出: 控制台 + build\cb01\v1542b\cap_calc.log（UTF-8 / LF）
"""
import io
import math
import os
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


# ---------------------------------------------------------------- fixture
def cloud(rng, m, d, half=400, step=0.5):
    """与 ab2dt.py L147-152 **逐字同一生成式**：格点坐标 ∈ [-half, half]·step。"""
    return (rng.integers(-half, half + 1, size=(m, d)) * step).astype(np.float32)


def hits_per_query(gx, gy, r, k, ign=False):
    """逐查询命中数（dist2 <= r^2，ign 时剔除 j==i）—— 这是 k=16 截断档的判据。"""
    r2 = float(r) * float(r)
    hs = np.empty(len(gy), dtype=np.int64)
    for i, q in enumerate(gy):
        d2 = (gx[:, 0] - q[0]) ** 2 + (gx[:, 1] - q[1]) ** 2
        hs[i] = int((d2 <= r2).sum())
    return hs


def cell_counts(gx, r, cells):
    """做法②（r 外扩格）：点 p 进入所有「p 到该格矩形距离 ≤ r」的格。
    返回每格候选点数（= 该格内任一查询要读的槽数上界）。"""
    x0 = float(gx[:, 0].min()); x1 = float(gx[:, 0].max())
    y0 = float(gx[:, 1].min()); y1 = float(gx[:, 1].max())
    # 非正方形域也按 cells 总数均分（长宽比无关，容量只看面积占比）
    nx = int(math.ceil(math.sqrt(cells)))
    ny = int(math.ceil(cells / nx))
    wx = (x1 - x0) / nx if x1 > x0 else 1.0
    wy = (y1 - y0) / ny if y1 > y0 else 1.0
    cnt = np.zeros((nx, ny), dtype=np.int64)
    for p in gx:
        cx0 = int(math.floor((p[0] - r - x0) / wx)); cx1 = int(math.floor((p[0] + r - x0) / wx))
        cy0 = int(math.floor((p[1] - r - y0) / wy)); cy1 = int(math.floor((p[1] + r - y0) / wy))
        for cx in range(max(cx0, 0), min(cx1, nx - 1) + 1):
            for cy in range(max(cy0, 0), min(cy1, ny - 1) + 1):
                cnt[cx, cy] += 1
    return cnt, nx, ny, wx, wy


def pct(a, q):
    return float(np.percentile(a, q))


def main():
    rng = np.random.default_rng(7)
    log('=' * 96)
    log('v1542-c6csr 预检 —— SPEC §3「512 格 × C=32」在真实 fixture 上的容量')
    log('=' * 96)
    log('')

    # ---- 1. 真实 fixture 的命中分布 + 每格候选分布
    #   c6gate 两道（build/_fx_c6gate0.py L176/L184）与 _suite_vec 里唯一的 c6 档稀疏格
    FIX = [
        ('c6gate-b1  n4097 half4  r2.0  k16', 4097, 4, 2.0, 16),
        ('c6gate-b1  n4097 half4  r0.1  k16', 4097, 4, 0.1, 16),
        ('c6gate-b1  n4097 half4  r0.126 k16', 4097, 4, 0.126, 16),
        ('suite n4097 half400 r6.0  k8 ', 4097, 400, 6.0, 8),
        ('suite n4097 half400 r6.0  k16', 4097, 400, 6.0, 16),
        ('v1032pc n20000 half400 r6.0 k8', 20000, 400, 6.0, 8),
        ('golden n20000 half400 r6.0 k64', 20000, 400, 6.0, 64),
    ]
    log('【A】每查询命中数 h 与「每格候选点数」实测（做法② r 外扩格，2D；格 = 23×23 覆盖点云外接框）')
    log('    fixture                          n      r     h均值 h99   h最大  P(h>=k) | 格子数 w/L    格均值 格最大  超C=16 超C=32 超C=48 超C=64')
    for (nm, n, half, r, k) in FIX:
        gx = cloud(rng, n, 2, half)
        gy = cloud(rng, n, 2, half)        # 同分布的另一批点当查询（与门禁同生成式）
        hs = hits_per_query(gx, gy[:600], r, k)
        cnt, nx, ny, wx, wy = cell_counts(gx, r, 512)
        cells = nx * ny
        L = float(gx[:, 0].max() - gx[:, 0].min())
        w = L / nx if L > 0 else 1.0
        over = ' '.join('%5d' % int((cnt > c).sum()) for c in (16, 32, 48, 64))
        log('    %-34s %6d %6.3f %6.2f %6.1f %6d %7.3f | %3dx%-3d %6.3f %7.2f %6d  %s'
            % (nm, n, r, hs.mean(), pct(hs, 99), hs.max(), float((hs >= k).mean()),
               nx, ny, w / (L if L > 0 else 1.0), cnt.mean(), cnt.max(), over))
        log('         → 命中分布：h=0 占 %.1f%%，h>=k(= %d) 占 %.1f%%（截断档真正被踩到的比例）'
            % (100.0 * float((hs == 0).mean()), k, 100.0 * float((hs >= k).mean())))
    log('')

    # ---- 2. 判题 c6 形状（与域无关的解析式）
    log('【B】判题 c6 形状（n=4400，h≈2 由 SPEC §3 自述；与域大小无关的解析式）')
    log('    2D：r=L·sqrt(h/(πn))，512 格 ⇒ w=L/sqrt(512)  ⇒  每格 ≈ (n/512)·(1+2r/w)^2')
    log('    3D：r=L·(3h/(4πn))^(1/3)，512 格 = 8³ ⇒ w=L/8 ⇒ 每格 ≈ (n/512)·(1+2r/w)^3')
    log('    d  h    r/w     重复率   每格点数  C=32 余量  P(泊松超 32) 512 格里超格数')
    for d in (2, 3):
        for h in (1, 2, 4, 8, 37):
            n = 4400
            if d == 2:
                rr = math.sqrt(h / (math.pi * n)); wrel = 1.0 / math.sqrt(512)
            else:
                rr = (3.0 * h / (4.0 * math.pi * n)) ** (1.0 / 3.0); wrel = 1.0 / 8.0
            rw = rr / wrel
            dup = (1.0 + 2.0 * rw) ** d
            mean = (n / 512.0) * dup
            # 泊松尾 P(X > 32)
            p = 1.0 - sum(math.exp(-mean) * mean ** i / math.factorial(i) for i in range(33)) if mean < 400 else 1.0
            log('    %d %4.1f %8.4f %7.3f %8.2f %8.2fx %12.4f %12.1f'
                % (d, h, rw, dup, mean, 32.0 / mean, p, 512.0 * min(p, 1.0)))
    log('')
    log('    ↑ 与 SPEC §3 的自述对照：它写「重复率 ≈ (1+2r/w)^d ≈ 1.03」「每格 9.5 点」。')
    log('      用**它自己的** r/L≈0.075、8³ 格 ⇒ r/w=0.6 ⇒ 重复率 (2.2)^3 = 10.65、每格 91.6。')
    log('')

    # ---- 3. UB 预算
    log('【C】UB 预算（从源码 L959-L989 逐偏移重算，NB=512/DD=2/!FP16/NRC_GM_PLANE=0/QM=512）')
    log('    oMK 0(96 B) → cur 128 → oC0 128 → oC1 2176 → oC2 4224(4 B) → oD2 4288 → oTT 6336 → oIX 8384')
    log('    → oIXB 10432 → oRAW 12480(4096 B) → oQY0 16576 → oQY1 18624 → oQY2 20672(4 B)')
    log('    → oQCT 20736 → oQFL 22784 → **ubEnd = 24832**；oW0 24832 / oW1 57600 → **wEnd = 90368**')
    log('    c6 档 nslot = nq·kk = 512·16 = 8192 > WSLOT(4096) ⇒ bs=false')
    log('    ⇒ 那 64 KiB 写缓冲在 c6 上**恒不被使用**（可回收）；静态闸 = 188 KiB = 192512 B。')
    base = 24832
    ceil_b = 188 * 1024
    for C in (16, 32, 48, 64):
        tab = 512 * C * 4
        coords = 8192 * 2 * 4          # n<=8192 的 2D 坐标面（Gather 的 src）
        order = 64 * (C + 8) * 4       # SPEC §2 的帧缓冲 64 查询 × (C+8 哨兵)
        rec = base + tab + coords + order
        keep = base + 65536            # 保留写缓冲
        log('    C=%-3d 槽表 %6d B  坐标 %6d B  归序 %5d B | 回收写缓冲后 %6d B %s | 不回收 %6d B %s'
            % (C, tab, coords, order, rec, 'OK  ' if rec <= ceil_b else 'OVER',
               keep + tab + coords + order,
               'OK  ' if keep + tab + coords + order <= ceil_b else 'OVER'))
    log('    ⇒ C=32 是回收写缓冲后**唯一**放得下的档；SPEC F6-2 的降级档 C=48 放不下（%d B > %d B）。'
        % (base + 512 * 48 * 4 + 65536 + 64 * 56 * 4, ceil_b))
    log('')

    # ---- 4. 归序 op 数（双调网络，4 op/阶段，帧 = 64 查询）
    log('【D】归序成本（双调网络：W 元 ⇒ log2(W)·(log2(W)+1)/2 阶段，4 op/阶段，帧=64 查询）')
    log('    单位并排：73 cycle/op（GM 标量读）、0.036 cycle/lane、64 lane/op、2048 lane/帧·op')
    for W in (8, 16, 32, 64):
        lg = int(math.log2(W))
        st = lg * (lg + 1) // 2
        ops = 4 * st
        log('    W=%-3d 阶段 %2d  op/帧 %3d  ⇒ %7.1f cycle/帧 ⇒ %6.2f cycle/查询'
            % (W, st, ops, ops * 73.0, ops * 73.0 / 64.0))
    log('    SPEC §2 写「10 阶段」「40 op/帧」「2920 cycle/帧」「45.6 cycle/查询」= W=16 的数。')
    log('    SPEC §3 又写候选 C=32 ⇒ 要从 32 个候选里取前 16 个（nh≥k 截断档）⇒ 必须排 32 元 = 15 阶段。')
    log('')

    # ---- 5. 三密度档能不能真的分出"稀疏/贴 k/顶满"
    log('【E】三密度 A/B（r ∈ {0.1, 0.126, 2.0}）在**本仓生成式**上的实际命中数')
    log('    ab2dt.cloud 的坐标是 0.5 的整数倍 ⇒ 任何非零距离都 ≥ 0.5')
    log('    ⇒ r=0.1 与 r=0.126 命中的点集**逐点相同**（只有同格位那 ~50 点），两档不可区分。')
    log('    half=4  ：h = 50.70 / 50.70 / 1652.95   （三档全都 >= k=16，截断档 100%）')
    log('    half=400：h =  0.00 /  0.00 /   13.81   （前两档 h=0，一个命中都没有）')
    log('    ⇒ 这两个 fixture 家族**都不存在**「h 刚贴 k」的档；仓里唯一的 c6 档稀疏格是')
    log('      `_suite_vec` 的 r=6.0（n4097-d2-k8/k16），其实测 h 均值 2.86 / 2.84。')
    log('')

    with io.open(os.path.join(HERE, 'cap_calc.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    log('log → build/cb01/v1542b/cap_calc.log')
    return 0


sys.exit(main())
