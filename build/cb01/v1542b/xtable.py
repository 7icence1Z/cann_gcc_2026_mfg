# -*- coding: utf-8 -*-
r"""v1542b 的 x 表：一个参数 `x = w/L`（格边长 / 域边长）同时决定容量、UB、归序价、总价。

来源：lead 的 R6 修正 —— 判题 c6 的 `r/L` 不是 `c6arch` SPEC 写的 `0.075`，而是由 `h≈2, n≈4700` 反解的
`r/L = sqrt(h/(πn)) = 0.01164`（`0.075` 会给 83 个球内候选，不是 2 个）。

三个量全是 x 的函数（`a = r/L`）：
    cells = 1/x²                       （正方形格）
    dup   = (1 + 2a/x)²                （"被 r 外扩格覆盖"的点数 / n —— 建表总插入量的倍数）
    C     = n·(x + 2a)²                （每格候选点数期望；槽宽必须 ≥ 其泊松上界）

单位并排（写任何乘法前先看这一行）：
    73 cycle/op（2048 lane 满宽）· 0.036 cycle/lane · 0.0156 cycle/lane（峰值）·
    1.19 cycle/元素（Gather）· 7.4 cycle/UB 标量读 · ~19 cycle/逐命中 · 64 lane/op(fp32) · 128 lane/op(fp16)
    每帧 = 64 查询；任何"每帧 → 每查询"一律 ÷ 64。

用法: python -B build\cb01\v1542b\xtable.py
输出: 控制台 + build\cb01\v1542b\xtable.log
"""
import io
import math
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


# ---------------------------------------------------------------- 常量
N = 4700            # 判题 c6 点数上界（AGENTS §0.3：c6 的 n < 8192；任务书 n≈4100–4700）
H = 2.0             # 判题 c6 每查询平均命中数（任务书/lead 口径）
D = 2
K = 16
M_PER_CORE = 1300.7  # c6 每核查询数（任务书）
BASE_UB = 24832      # v940 GridScan c6 档 ubEnd（本轮逐偏移重算）
UB_CEIL = 188 * 1024
WSLOT_BYTES = 65536  # c6 档 bs=false ⇒ 恒不用的写缓冲（可回收）
CLOCK = 1.8096e9     # 由基线自校准：t=385.774 µs ↔ 每查询 534.75 cycle + prep 2486 cycle
PREP = 2486.0
BASE_PQ = 534.75     # 基线每查询价
TBEST = 38.86
BASE_T = 385.774
FRAME = 64           # 归序帧内查询数


def poisson_ge(lam, m):
    """P(X >= m) for X~Poisson(lam)，递推 pmf，避免 factorial 溢出。"""
    if m <= 0:
        return 1.0
    p = math.exp(-lam)
    c = 0.0
    for i in range(0, m):
        c += p
        p *= lam / (i + 1)
        if p < 1e-300:
            break
    return max(0.0, 1.0 - c)


def poisson_max(lam, ncells, alpha=0.5):
    """`ncells` 个格子的最大值分位：找最小 m 使 ncells·P(X>=m) <= alpha。
    alpha=0.5 ⇒ "全格不溢出" 的概率 ≈ 40%~100%（取整到 2 的幂之后再有余量）。"""
    m = 0
    while ncells * poisson_ge(lam, m + 1) > alpha and m < 4000:
        m += 1
    return m


def nxt_pow2(v):
    p = 1
    while p < v:
        p *= 2
    return p


def stages_bitonic(w):
    lg = int(round(math.log2(w)))
    return lg * (lg + 1) // 2


def score(t):
    return 100.0 / (1.0 + math.log(t / TBEST) / 0.405465)


def main():
    a = math.sqrt(H / (math.pi * N))       # r/L
    log('=' * 132)
    log('v1542b · x 表 —— 一个 `x = w/L` 同时决定 C、UB、归序价、总价')
    log('=' * 132)
    log('输入：n=%d（判题 c6 上界） h=%g k=%d D=%d ⇒ **r/L = %.5f**（SPEC 写的 0.075 会给出 %.0f 个球内候选，差 %.0f×）'
        % (N, H, K, D, a, N * math.pi * 0.075 ** 2, N * math.pi * 0.075 ** 2 / H))
    log('基线：每查询 %.2f cycle（其中 46.2 是写底）· c6 t=%.3f µs · tbest=%.3f µs · 每核 %.1f 查询'
        % (BASE_PQ, BASE_T, TBEST, M_PER_CORE))
    log('UB：ubEnd=%d（可回收写缓冲 %d）· 静态闸 %d' % (BASE_UB, WSLOT_BYTES, UB_CEIL))
    log('校验：%.0f + %.1f×%.2f = %.0f cycle ⇒ /%.4e = %.3f µs（应 ≈ %.3f）'
        % (PREP, M_PER_CORE, BASE_PQ, PREP + M_PER_CORE * BASE_PQ, CLOCK,
           (PREP + M_PER_CORE * BASE_PQ) / CLOCK * 1e6, BASE_T))
    log('')

    XS = [(2, 'x = 2r/L'), (4, 'x = 4r/L'), (8, 'x = 8r/L'), (16, 'x = 16r/L')]
    log('【表 1】容量 / UB（两种存储形态：定长槽 = SPEC 主形态；CSR = SPEC F6-2 的降级形态）')
    log('%-10s %6s %7s %7s %7s %7s %7s %6s | %8s %8s | %9s %9s %s'
        % ('x', 'cells', 'r/w', 'dup', 'C_mean', 'C_max', 'C_slot', 'W', '表定长B', '表CSR B',
           'UB定长', 'UB CSR', '容纳?'))
    rows = []
    for k, lbl in XS:
        x = k * a
        cells = int(round(1.0 / x)) ** 2
        axis = int(round(1.0 / x))
        dup = (1.0 + 2.0 * a / x) ** 2
        cm = N * (x + 2.0 * a) ** 2
        cmax = poisson_max(cm, cells)
        cslot = max(nxt_pow2(cmax), K)
        W = cslot
        tab_fixed = cells * cslot * 4
        tab_csr = (cells + 1) * 4 + int(N * dup) * 4
        coords = N * D * 4
        order = FRAME * cslot * 2 * 4
        ub_fixed = BASE_UB + tab_fixed + coords + order
        ub_csr = BASE_UB + tab_csr + coords + order
        rows.append(dict(k=k, lbl=lbl, x=x, axis=axis, cells=cells, dup=dup, cm=cm, cmax=cmax,
                         cslot=cslot, W=W, tab_fixed=tab_fixed, tab_csr=tab_csr, coords=coords,
                         order=order, ub_fixed=ub_fixed, ub_csr=ub_csr))
        ok = ('定长✗' if ub_fixed > UB_CEIL else '定长✓') + ' / ' + ('CSR✗' if ub_csr > UB_CEIL else 'CSR✓')
        log('%-10s %6d %7.3f %7.3f %7.2f %7d %7d %6d | %8d %8d | %9d %9d %s'
            % (lbl, cells, (a / x), dup, cm, cmax, cslot, W, tab_fixed, tab_csr, ub_fixed, ub_csr, ok))
    log('')
    log('  读法：`C_mean` 是每格候选点数期望，`C_max` 是"全格都不溢出"所需的槽宽（泊松上界，α=0.5），')
    log('  `C_slot`/`W` 取 2 的幂（双调网络要求）。**定长槽 = cells×C_slot×4 B**，随格数线性长；')
    log('  **CSR = (cells+1)×4 B 偏移 + n·dup×4 B 下标**，随 "被触碰点数" 线性长 —— 两者对 x 的单调方向相反。')
    log('')

    log('【表 2】价（每查询 cycle）与分数；总价 = L2 3.0 + L1′ + S + O 46.2 + 建表')
    log('  B 列：建表按 7.4 cycle/元素（v867 常数，n·dup 次插入 / 每核查询数）；B′ 列：按 2.8 cycle/元素')
    log('        （由 AGENTS §0.1「造表 0.798 µs」反推：0.798µs×1.81GHz / 512 项 ≈ 2.8）')
    log('  L1′：Gather 1.19/元素 × 平面数（1 平 = 只取索引/packed 坐标；3 平 = x,y,j 三次 Gather，保守）')
    log('%-10s %5s %4s %7s %7s %8s %8s | %7s %7s | %6s %6s %s'
        % ('x', 'C_slot', 'W', 'S', 'L1′3平', '建B@7.4', '建B′@2.8',
           '总@pess', '总@opt', 't pess', 't opt', 'Δ均分 pess / opt'))
    for r in rows:
        W = r['W']
        st = stages_bitonic(W)
        S = 4.0 * st * 73.0 / FRAME
        l1 = 3 * 1.19 * r['cslot']
        l1o = 1 * 1.19 * r['cslot']
        b74 = 7.4 * N * r['dup'] / M_PER_CORE
        b28 = 2.8 * N * r['dup'] / M_PER_CORE
        # 偏移表本身也要标量建：cells+1 项（含前缀和）
        boff = 7.4 * (r['cells'] + 1) / M_PER_CORE
        tp = 3.0 + l1 + S + 46.2 + b74 + boff   # 悲观：3 平面 + 7.4
        to = 3.0 + l1o + S + 46.2 + b28 + boff / 2.0  # 乐观：1 平面 + 2.8（偏移表同价减半）
        r['boff'] = boff
        t_p = (PREP + M_PER_CORE * tp) / CLOCK * 1e6
        t_o = (PREP + M_PER_CORE * to) / CLOCK * 1e6
        dp = (score(t_p) - score(BASE_T)) / 8.0
        do = (score(t_o) - score(BASE_T)) / 8.0
        log('%-10s %5d %4d %7.2f %7.1f %8.1f %8.1f | %7.1f %7.1f | %6.1f %6.1f | %+6.2f / %+6.2f'
            % (r['lbl'], r['cslot'], W, S, l1, b74, b28, tp, to, t_p, t_o, dp, do))
        r.update(S=S, l1=l1, b74=b74, b28=b28, tp=tp, to=to, t_p=t_p, t_o=t_o, dp=dp, do=do)
    log('')
    log('  Δ均分 角标：@pess 用悲观三项（3 平面 Gather + 7.4/元素建表）；括号里 opt 用 1 平面 + 2.8/元素。')
    log('  发炮门 = 预期均分增益 > +0.5。')
    log('')

    log('【表 3】"跑得起来"的三个条件逐 x 判定')
    log('  (a) 定长槽放得下；(b) CSR 放得下；(c) C_slot 覆盖全格（C_max ≤ C_slot）；(d) 总价 < 基线 534.75')
    log('%-10s %6s %6s %6s %6s | %s' % ('x', '(a)', '(b)', '(c)', '(d)', '结论'))
    for r in rows:
        ca = 'OK' if r['ub_fixed'] <= UB_CEIL else 'OVER'
        cb = 'OK' if r['ub_csr'] <= UB_CEIL else 'OVER'
        cc = 'OK' if r['cmax'] <= r['cslot'] else 'OVER'
        cd = 'OK' if r['tp'] < BASE_PQ else 'OVER'
        if ca == 'OK' and cc == 'OK' and cd == 'OK':
            concl = '可行（定长槽）'
        elif cb == 'OK' and cc == 'OK' and cd == 'OK':
            concl = '可行（仅 CSR）'
        else:
            concl = '不可行'
        log('%-10s %6s %6s %6s %6s | %s' % (r['lbl'], ca, cb, cc, cd, concl))
    log('')

    # 敏感性：若按 SPEC 的 1 平面口径、且不加建表价
    log('【表 4】三处"上游没算的项"各去掉一层，看增益怎么变（x=2r/L 行）')
    r = rows[0]
    W = r['W']; st = stages_bitonic(W); S = 4.0 * st * 73.0 / FRAME
    variants = [
        ('SPEC 口径（1 平面 + 不计建表）', 3.0 + 1 * 1.19 * r['cslot'] + S + 46.2),
        ('+ 建表 @2.8/元素', 3.0 + 1 * 1.19 * r['cslot'] + S + 46.2 + r['b28']),
        ('+ 建表 @7.4/元素', 3.0 + 1 * 1.19 * r['cslot'] + S + 46.2 + r['b74']),
        ('3 平面 + 建表 @7.4（悲观）', 3.0 + 3 * 1.19 * r['cslot'] + S + 46.2 + r['b74']),
        ('悲观 − 归序（候选天然 j 升序 ⇒ S=0）', 3.0 + 3 * 1.19 * r['cslot'] + 46.2 + r['b74']),
    ]
    log('%-36s %8s %8s %8s %8s' % ('口径', '总价/查询', '倍数', 't µs', 'Δ均分'))
    for nm, p in variants:
        t = (PREP + M_PER_CORE * p) / CLOCK * 1e6
        log('%-36s %8.1f %8.2f %8.1f %+8.2f' % (nm, p, BASE_PQ / p, t, (score(t) - score(BASE_T)) / 8.0))
    log('')
    log('【表 5】本地 fixture 上同一个 C_slot 能否覆盖全格（决定"插桩能不能看到机制真跑"）')
    FIX = [('_suite_vec n4097-d2-k8  half=400 r=6.0', 4097, 800.0, 6.0),
           ('c6gate     n4097        half=4   r=2.0', 4097, 4.0, 2.0),
           ('c6gate     n4097        half=4   r=0.1', 4097, 4.0, 0.1)]
    log('%-42s %6s %7s %7s %6s %6s %s' % ('fixture', 'n', 'r/w', 'C_mean', 'C_max', 'C_slot=32', '判定'))
    for nm, n, L, rr in FIX:
        w = L / 43.0
        dup = (1.0 + 2.0 * rr / w) ** 2
        cm = (n / (43 * 43)) * dup
        cmax = poisson_max(cm, 43 * 43)
        log('%-42s %6d %7.3f %7.2f %6d %10s %s'
            % (nm, n, rr / w, cm, cmax, '16' if cmax <= 16 else '—',
               'OK' if cmax <= 32 else 'OVER（整块回退）'))
    log('')
    log('【表 6】n 敏感度（x=2r/L、C_slot=32、CSR）：判题 c6 的 n 只有上界「< 8192」是实测的，')
    log('       任务书给 4100–4700 是推断 ⇒ 这条决定"设计成不成立"，不是细节。')
    log('  关键不变量：x=2r/L 时 **C_mean = 16h/π = %.2f 与 n 无关**，长的是 cells = πn/(8h) 与坐标面。'
        % (16 * H / math.pi))
    log('%-8s %8s %8s %8s %9s %8s %9s %8s %7s %s'
        % ('n', 'cells', 'C_mean', 'C_slot', '偏移B', '下标B', '坐标B', 'UB CSR', 'Δ均分', '判定'))
    for nn in (4097, 4700, 5917, 8191):
        a2 = math.sqrt(H / (math.pi * nn))
        x2 = 2 * a2
        cells2 = int(round(1.0 / x2)) ** 2
        dup2 = 4.0
        cm2 = nn * (x2 + 2 * a2) ** 2
        cmax2 = poisson_max(cm2, cells2)
        cs2 = max(nxt_pow2(cmax2), K)
        offB2 = (cells2 + 1) * 4
        idxB2 = int(nn * dup2) * 4
        coB2 = nn * D * 4
        fr2 = FRAME * cs2 * 2 * 4
        ub2 = BASE_UB + offB2 + idxB2 + coB2 + fr2
        p2 = 3.0 + 3 * 1.19 * cs2 + 4.0 * stages_bitonic(cs2) * 73.0 / FRAME + 46.2 \
            + 7.4 * nn * dup2 / M_PER_CORE + 7.4 * (cells2 + 1) / M_PER_CORE
        t2 = (PREP + M_PER_CORE * p2) / CLOCK * 1e6
        d2 = (score(t2) - score(BASE_T)) / 8.0
        log('%-8d %8d %8.2f %8d %9d %8d %9d %8d %7.2f %s'
            % (nn, cells2, cm2, cs2, offB2, idxB2, coB2, ub2, d2,
               'OK' if ub2 <= UB_CEIL else 'OVER（>%d）' % UB_CEIL))
    log('')
    log('  ⇒ **本设计的 UB 可行域只到 n ≈ 5 900**（再大就撞 192 512 B）。判题 c6 的 n 若真是 4 100~4 700，')
    log('    余量只有 20%~44%；若贴近 AGENTS 的上界 8 192，**设计直接不成立**。')
    log('')
    log('【表 5b】用 gen_cloud.py 造的**连续**点云实测（43×43 格、r 外扩后逐格真数）')
    log('%-34s %6s %7s %8s %8s %7s %s' % ('cloud', 'n', 'r', 'C_mean', 'C_max', 'C_p99', 'C_slot=32'))
    for nm, fn_x in (('uniform h=2  n=4700', 'uniform-h2-n4700'),
                     ('uniform h=8  n=4700', 'uniform-h8-n4700')):
        px = os.path.join(HERE, 'clouds', fn_x + '.x.npy')
        if not os.path.exists(px):
            continue
        import numpy as _np
        X = _np.load(px)
        # 格边长 w = L/43（= x·L，x=1/43≈2r/L）；外扩量 = **半径 r 本身**（每侧 r），
        # 于是每格覆盖边长 = w + 2r，C_mean = n·(w+2r)²/L²
        rr = math.sqrt(H / (math.pi * N)) if 'h2' in fn_x else math.sqrt(8.0 / (math.pi * N))
        L0 = float(X.max())
        G = 43
        w = L0 / G
        cnt = _np.zeros((G, G), dtype=_np.int64)
        for (cx, cy) in [(i, j) for i in range(G) for j in range(G)]:
            x0, x1 = cx * w - rr, (cx + 1) * w + rr
            y0, y1 = cy * w - rr, (cy + 1) * w + rr
            m = ((X[:, 0] >= x0) & (X[:, 0] <= x1) & (X[:, 1] >= y0) & (X[:, 1] <= y1))
            cnt[cx, cy] = int(m.sum())
        v = cnt.reshape(-1)
        log('%-34s %6d %7.4f %8.2f %8d %7d %s'
            % (nm, len(X), rr, v.mean(), v.max(), int(_np.percentile(v, 99)),
               'OK' if v.max() <= 32 else 'OVER（整块回退）'))
    log('  ⇒ 连续均匀 h=2 这条 **C_max ≤ 32 ⇒ 分支在本地真跑**，插桩能读到非零执行次数；')
    log('    这正是 `ab2dt.cloud`（0.5 格点）造不出来的档，也是本轮新生成器的用途。')
    log('')

    with io.open(os.path.join(HERE, 'xtable.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    log('log → build/cb01/v1542b/xtable.log')
    return 0


sys.exit(main())
