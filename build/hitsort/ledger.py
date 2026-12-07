# -*- coding: utf-8 -*-
"""hitsort 台账：把「删池排序、只排命中」的账用实测输入 + 价格律算出来（不手算）。

输入（全部来自 build/hitsort/probe.py 对 v2571-yub 的实测，bn=40，三 fixture）：
  al=245.01  qn=7.266  h̄=16.31 (half=400) / 36.82 (half=265) / 137.08 (half=136)
  池排序实测：Sort32 1.000 次/245.0 对，MrgSort 2.993 次/489.4 对 ⇒ 3.00·al 对/次
价格（全部带出处，不许自己发明）：
  po(lane) = 73 + 0.036·lane            FACTS §63.36 + v886/celltab 校准
  Gather   = 73 + 1.19·lane             FACTS §49.1（1600 cycle / 3 Gather / 7 iters of 64）
  GatherMask = 73 + 0.34·lane           FACTS §12.23/§12.24（v858-gm2x / v859-gm8x 放大）
  Sort32/MrgSort = 73 + lane·rho        rho ∈ {1.00 (官方 A2 表), 2.38 (c4_deep §7-C 模型, [UNVERIFIED])}
  PipeBarrier 1.04 / PIPE_ALL 1.04      FACTS §24 律 1
  Cast = 0（BUCKETS：91.06% 的 UB 标量访问是只在本地用的 Cast 重载，判免费）

用法：python -X utf8 -B build/hitsort/ledger.py
"""
import sys

# ---------------- 实测输入 ----------------
MEAS = {
    'half400': dict(al=245.01, qn=7.266, h=16.31, pool_calls=1042, qsum=7571),
    'half265': dict(al=244.85, qn=7.248, h=36.82, pool_calls=1045, qsum=7574),
    'half136': dict(al=424.64, qn=13.558, h=137.08, pool_calls=559, qsum=7579),
}
S32C, S32P = 1.000, 245.0      # 每次池排序调用
MGC, MGP = 2.993, 489.4
AL_MEAN = 245.01

# ---------------- 价格律 ----------------
def po(lane):
    return 73.0 + 0.036 * lane

GATHER_LANE = 1.19
GMSK_LANE = 0.34
BAR = 1.04


# ---------------- 池排序（要删掉的那个） ----------------
def pool_per_cell(al, rho, gamma=GATHER_LANE):
    """RadiusSortPoolG 每次调用的价（c），DD=2。逐条对 L4011-4045。"""
    ops = 10 * po(al)                     # 5 key + 2 Add + 3 Adds
    gath = 4 * (73.0 + gamma * al)        # Gather(res) + 3 平面搬运
    iss = (S32C + MGC) * 73.0             # 排序调用发射（4 次）
    pairs = (S32P + MGP) / AL_MEAN * al * rho   # 3.00·al 对（按实测比例随 al 缩放）
    bar = 9 * BAR
    return dict(ops=ops, gath=gath, iss=iss, pairs=pairs, bar=bar,
                total=ops + gath + iss + pairs + bar)


# ---------------- 命中端排序（要换上的那个） ----------------
def hit_per_cell_batched(qn, h, K, rho, gamma=GATHER_LANE, prep_ops=2,
                         ext_batched=False, cast_priced=False):
    """整批形态：prep 在 w = qn·K 上做一次，Sort32 一次，MrgSort 逐查询，取出见 ext_batched。

    prep_ops：
      2 = Muls(-1) 做键 + Cast 做 payload（幽灵键 +1 靠 `Gather` 基址右移吃掉 —— 父包 qsArm 就是这么干的）
      6 = 再加 Maxs/Mins/Muls(1e30)/Sub 把幽灵键压成 -1e30（幽灵排尾 ⇒ 取出可整批一次做完）
    ext_batched：True ⇒ 一条 GatherMask 在 w 上取出（0.34/lane，需要幽灵排尾）；
                 False ⇒ 逐查询 Gather（1.19/lane，靠基址右移，prep 只要 2 条）
    cast_priced：被删掉的 base Cast（逐查询、nc8 lane）算不算钱。BUCKETS 实测判它 0（91.06% 的
                 UB 标量访问是只在本地用的 Cast 重载）；这里给出"若它其实按 po 计价"的上界。
    """
    w = qn * K
    ops = prep_ops * po(w)
    s32 = 73.0 + w * rho
    mrg = qn * (73.0 + K * rho)
    if ext_batched:
        ext = 73.0 + gamma * w
    else:
        ext = qn * (73.0 + K * gamma)
    sub = (qn * po(h)) if cast_priced else 0.0
    return dict(ops=ops, s32=s32, mrg=mrg, ext=ext, sub=sub,
                total=ops + s32 + mrg + ext - sub)


def hit_per_query64(qn, h, K, rho, gamma=GATHER_LANE):
    """逐查询 64 窗（不做任何批处理）：4 条 prep 都按查询做一遍。"""
    per_q = (4 * po(K) + (73.0 + K * rho) + (73.0 + K * rho) + (73.0 + gamma * K))
    return per_q * qn


def hit_per_query_existing(qn, h, K, rho, gamma=GATHER_LANE):
    """父包**已经实现**的逐查询形态（qsArm，L5550-5587）：96-lane 窗口，4×Sort32 + 1×MrgSort。

    4 条 prep op 在 pad8(<=96) 上 + Sort32(4 块=128 对) + MrgSort(4 run=128 对) + Gather(nc8<=96)。
    这就是「把现成那 7 条 op 直接搬到 spOK 臂」的形态 —— 不加任何批处理技巧。
    """
    pad = min(96.0, max(8.0, ((h + 7) // 8) * 8))
    win = 128.0                     # 排序窗口（4 块）
    per_q = (4 * po(pad) + (73.0 + win * rho) + (73.0 + win * rho)
             + (73.0 + gamma * min(win, pad + 8)))
    return dict(per_q=per_q, total=qn * per_q)


def main():
    print('=' * 116)
    print('hitsort 台账（脚本算，不手算）  al=%.2f  qn=%.3f  h=%.2f' % (AL_MEAN, 7.266, 36.82))
    print('=' * 116)
    print('')
    print('【A】池排序每次调用的逐项价（al=%.1f，DD=2，rho=1.00）' % AL_MEAN)
    p = pool_per_cell(AL_MEAN, 1.00)
    for k in ('ops', 'gath', 'iss', 'pairs', 'bar'):
        print('   %-6s %8.1f c' % (k, p[k]))
    print('   %-6s %8.1f c/cell  ⇒ %.1f c/query（qn=7.25）  ⇒ %.1f 对 proposal/query' % (
        'TOTAL', p['total'], p['total'] / 7.266, (S32P + MGP) / 7.266))
    print('')
    print('【B】五种「命中端排序」形态 vs 池排序（x/c = 每格，/q = 每查询）')
    hdr = ('%-34s %9s %9s %9s %9s %9s %9s' %
           ('形态', 'hit/cell', 'pool/cell', 'net/cell', 'net/query', 'hit/query', '结论'))
    print(hdr)
    print('-' * 116)
    for rho in (1.00, 2.38):
        forms = [
            ('① 父包现成 qsArm（96 窗，逐查询）',
             hit_per_query_existing(7.266, 36.82, 96, rho)['total']),
            ('② 逐查询 64 窗（prep 也逐查询）',
             hit_per_query64(7.266, 36.82, 64, rho)),
            ('③ 整批 prep 6 条 + Gather 取出',
             hit_per_cell_batched(7.266, 36.82, 64, rho, prep_ops=6)['total']),
            ('④ 整批 prep 2 条 + Gather 取出（最优可行）',
             hit_per_cell_batched(7.266, 36.82, 64, rho, prep_ops=2)['total']),
            ('⑤ 整批 prep 2 条 + GatherMask 取出（最优理论）',
             hit_per_cell_batched(7.266, 36.82, 64, rho, prep_ops=2, gamma=GMSK_LANE)['total']),
        ]
        for name, hit in forms:
            pool = pool_per_cell(AL_MEAN, rho)['total']
            net = pool - hit
            print('%-38s %9.1f %9.1f %9.1f %9.1f %9.1f %9s' % (
                name + (' (r=%.2f)' % rho), hit, pool, net, net / 7.266, hit / 7.266,
                '建' if net / 7.266 >= 150 else '不建'))
        print('')
    print('【C】门槛反解：要净 ≥150 c/query，需要多少查询共享一次池排序？（逐形态求根）')
    QN0 = 7.266

    def hit_of(f, q, rho):
        # ⚠️ rho 必须由调用方传入：写成闭包 lambda 里冻结 1.0，会把 rho=2.38 的命中端按 1.0 计价
        #    ⇒ 门槛被推高（本函数第一版就踩了这个，ρ=2.38 的 ④ 报 12.06 而真值 4.1）。
        if f == 0:
            return hit_per_query_existing(q, 36.82, 96, rho)['total']
        if f == 1:
            return hit_per_query64(q, 36.82, 64, rho)
        if f == 2:
            return hit_per_cell_batched(q, 36.82, 64, rho, prep_ops=6)['total']
        if f == 3:
            return hit_per_cell_batched(q, 36.82, 64, rho, prep_ops=2)['total']
        return hit_per_cell_batched(q, 36.82, 64, rho, prep_ops=2, gamma=GMSK_LANE)['total']

    FORMS_C = [('① 父包 qsArm', 0), ('② 逐查询 64 窗', 1), ('③ 整批 6op+Gather', 2),
               ('④ 整批 2op+Gather', 3), ('⑤ 整批 2op+GatherMask', 4)]
    # net(qn) = F/qn - D 在 qn 上单调减（al ∝ qn ⇒ 池的固定项被摊薄）；二分求 net=150 的根
    for rho in (1.00, 2.38):
        print('   rho=%.2f：' % rho)
        for name, f in FORMS_C:
            def net_q(qn, f=f, rho=rho):
                al = AL_MEAN / QN0 * qn           # 拼池后 al ∝ qn（本仓实测的比例）
                return (pool_per_cell(al, rho)['total'] - hit_of(f, qn, rho)) / qn
            lo, hi = 0.5, 64.0
            for _ in range(80):
                mid = (lo + hi) / 2
                if net_q(mid) >= 150:
                    lo = mid
                else:
                    hi = mid
            print('      %-22s 需要 qn <= %5.2f   （实测 7.27 ⇒ %s）' % (
                name, lo, '达标' if lo >= QN0 else '差 {:.2f}×'.format(QN0 / lo)))
    print('   ⇒ 五种形态里只有 ⑤（整批 + GatherMask 取出）离门槛最近，其余都要 qn 腰斩。')
    print('')
    print('【H】就算踩满 150 c/query，值多少分？（AGENTS §0.2：c4 每 1% 提速 = 0.009 均分）')
    for tag, cq in (('④ 可行形态 +70.9', 70.9), ('⑤ 理论最优 +125.3', 125.3),
                    ('门槛本身 150', 150.0)):
        pct = cq / 3996.6 * 100.0
        print('   %-20s = 帧的 %5.2f%%  ⇒ 均分 +%.3f（发炮门槛是 +0.5）' % (tag, pct, pct * 0.009))
    print('')
    print('【G】上界敏感性：把两处「本地量不出来」的价各往最有利方向推，看能不能碰到 150')
    print('    (a) ρ = 官方 A2 表 1.00（模型值 2.38 的对照组）')
    print('    (b) 取出用一条整批 GatherMask（0.34/lane），代价是 prep 从 2 条涨到 6 条')
    print('    (c) 被删掉的 base Cast 若真按 po 计价（BUCKETS 实测判 0）')
    best = (-1e9, None)
    for rho in (1.00, 2.38):
        for ext_b in (False, True):
            for cp in (False, True):
                prep = 6 if ext_b else 2
                hit = hit_per_cell_batched(7.266, 36.82, 64, rho, prep_ops=prep,
                                           ext_batched=ext_b, cast_priced=cp)['total']
                pool = pool_per_cell(AL_MEAN, rho)['total']
                net = (pool - hit) / 7.266
                if net > best[0]:
                    best = (net, (rho, ext_b, cp))
                print('    ρ=%.2f 整批取出=%-5s Cast计价=%-5s ⇒ net %+8.1f c/query  %s' % (
                    rho, 'Y' if ext_b else 'N', 'Y' if cp else 'N', net,
                    '≥150 建' if net >= 150 else ''))
    print('    ⇒ 全部 8 种组合的最大值 = %+.1f c/query（ρ=%.2f, 整批取出=%s, Cast计价=%s）' % (
        best[0], best[1][0], 'Y' if best[1][1] else 'N', 'Y' if best[1][2] else 'N'))
    print('    ⇒ 只有「三条全成立」才越线；其中 (b)(c) 各自与 BUCKETS/FACTS 的实测口径冲突，')
    print('      而 (a) 是本地量不出来的那个 ρ —— 这正是本包不建的理由，而不是「差一点就能建」。')
    print('')
    print('【D】把 h>K 回退算进去（K=64）：h>64 的查询比例实测 = 0.000%（7574 条里 0 条）')
    print('   ⇒ 回退分支在判题形状上真执行 0 次；它不是成本项，也不救任何账。')
    print('   ⇒ 反过来：h=137 的稠密 fixture 上 h>64 = 99.6%，此时回退到整池排序 = 父包原路，')
    print('      收益恒 0（这就是父包 qsWant 里 al64>=512 那道门在做的事）。')
    print('')
    print('【E】3996.6 c/query 这个数怎么读')
    print('   418.653 us × 1.81 GHz = %.1f kcycle/核；m/40 = %.2f 查询/核' % (
        418.653e-6 * 1.81e9 / 1e3, 7585 / 40.0))
    print('   ⇒ %.1f kcycle / 189.6 = %.1f c/query  —— 分母是**每核查询数**，不是格数。' % (
        418.653e-6 * 1.81e9 / 1e3, 418.653e-6 * 1.81e9 / 189.6))
    pool = pool_per_cell(AL_MEAN, 1.00)['total'] / 7.266
    print('   ⇒ 池排序只占 3996.6 的 %.1f%%（%.1f c/query）；「85%% 未归因」不可能是它。' % (
        100.0 * pool / 3996.6, pool))
    print('')
    print('【F】「排 245 只为输出 37」这句为什么反过来')
    print('   245 点/次 ÷ 7.25 查询/次 = %.1f 点/查询（摊销后的浪费）' % (AL_MEAN / 7.266))
    print('   池排序 3.00·al 对/次 = %.1f 对/查询' % (3.0 * AL_MEAN / 7.266))
    print('   命中端 64 窗 = 128 对/查询（Sort32 64 + MrgSort 64）—— **比它要替换的东西多 27%**')
    print('   ⇒ 37 个命中排一次并不比 245 个点排一次便宜，因为 245 那一次服务 7.25 条查询。')
    return 0


if __name__ == '__main__':
    sys.exit(main())
