# -*- coding: utf-8 -*-
# =====================================================================
# [halfw] Q2/Q4 计账：fp16-native 的 op 数、每格 µs、均分
#
# 纪律：
#   * cycle / µs 是**模型输出**，不是实测。标签 [本地 fixture 计算]。
#   * 分数一律走四步：比值 -> ÷ln1.5 -> +1 -> 100÷；比值 <= 1 先封顶 100。
#   * 单价只有一个来源：`radius.cpp` L1811 的 rho = 0.156 cyc/对（v648 c4/c5 基线反解）。
#     rho 覆盖的是**fp32 d2 链 6 条 op（含 1 条 Compares）在 64 lane 上 = 12 迭代/128 点**
#     ⇒ 迭代单价 P = 0.156 / (12/128) = 1.664 cyc/迭代。
#     Cast / Gather 的价用同一个 P（**假设**，标 [UNVERIFIED]）。
#
# 用法： python -B build/cb01/halfw/benefit.py
# =====================================================================
import io
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = []
F = 1803.0          # cycles / us（910B 1.803 GHz ⇒ 1 us = 1803 cycle）
LN15 = math.log(1.5)
RHO = 0.156         # cyc / (query,point) 对，fp32 D=2 d2 链（源码 L1811）
P_ITER = RHO / (12.0 / 128.0)   # = 1.664 cyc / (64-lane 迭代)


def log(s=''):
    OUT.append(s)
    print(s)


def score(us, tb):
    """四步：比值 -> ÷ln1.5 -> +1 -> 100÷；比值 <= 1 封顶 100。"""
    ratio = us / tb
    if ratio <= 1.0:
        return 100.0, ratio, None, None, None
    l = math.log(ratio)
    q = l / LN15
    s = 100.0 / (1.0 + q)
    return s, ratio, l, q, s


BASE_US = {'c1': 8.850, 'c2': 7.240, 'c3': 69.754, 'c4': 584.988,
           'c5': 266.638, 'c6': 385.774, 'c7': 8.983, 'c8': 7.297}
TB = {'c1': 5.130, 'c2': 4.527, 'c3': 32.367, 'c4': 85.356,
      'c5': 67.390, 'c6': 38.860, 'c7': 5.197, 'c8': 4.660}

# 判题机形状（AGENTS §0.3 / FACTS §3；* = 未单测，取上界）
CELL = {
    'c3': dict(D=2, n=16385, m=1280, B=40, tag='m 未单测；1280 让向量计账自洽'),
    'c7': dict(D=3, n=4096,  m=75,   B=20, tag='*n<4097 取 4096；*D 未单测'),
    'c8': dict(D=2, n=4096,  m=20,   B=20, tag='*n<4097 取 4096'),
}


def iterations_per_128(D):
    """每 128 个点、每通道的向量迭代数（1 迭代 = 256 B = 128 half / 64 float）。"""
    arith = 5 if D == 2 else 8          # 源码 L768-783 的 d2 链
    cmp_ = 1                            # CompareScalar / Compares
    cast = 2 * D                        # half->float，官方: 64 元素/迭代
    gath = D + 1                        # D 次去交错 Gather + 1 次 GatherMask
    cur = dict(cast=cast, arith=arith * 2, cmp=cmp_ * 2, gath=gath * 2)
    nat = dict(cast=0, arith=arith * 1, cmp=cmp_ * 1, gath=gath * 1)
    return cur, nat


def main():
    log('=' * 108)
    log('[halfw] Q2/Q4 计账（全部为[本地 fixture 计算]：模型算术，不是实测）')
    log('=' * 108)
    log('单价来源：[源码] radius.cpp L1811  rho = 0.156 cyc/(查询,点) 对'
        '（v648 的 c4/c5 真机基线反解）')
    log('           ⇒ 迭代单价 P = rho / (6 op × 2 迭代/128 点 ÷ 128 点) = %.4f cyc/迭代'
        % P_ITER)
    log('')

    # ---------------------------------------------------------------- 基线对账
    log('-- 0. 基线对账（用题目给的 tbest 表复算 8 格均分，检验四步法）--')
    tot = 0.0
    for c in ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']:
        s, r, l, q, _ = score(BASE_US[c], TB[c])
        tot += s
        log('   %s  %8.3f us / tbest %8.3f = %.4f 倍  ln=%.5f  /ln1.5=%.5f  分=%.3f'
            % (c, BASE_US[c], TB[c], r, l, q, s))
    log('   均分 = %.4f   （榜上公布 33.595，残差 %+.4f）' % (tot / 8, tot / 8 - 33.595))
    log('')

    # ---------------------------------------------------------------- op 数
    log('-- 1. 每 128 个点、每通道的向量迭代数（现状 vs fp16-native）--')
    log('   官方口径：1 迭代 = 256 B；half ⇒ 128 元素，float ⇒ 64 元素')
    log('   官方口径：Cast 输入输出宽度不同时「按字节较大者」算'
        ' ⇒ half->float 只 64 元素/迭代')
    for D in (2, 3):
        cur, nat = iterations_per_128(D)
        sc = sum(cur.values())
        sn = sum(nat.values())
        log('')
        log('   D=%d' % D)
        log('      %-10s %-12s %-12s' % ('段', '现状(迭代)', 'fp16-native'))
        for k in ('cast', 'arith', 'cmp', 'gath'):
            log('      %-10s %-12d %-12d' % (k, cur[k], nat[k]))
        log('      %-10s %-12d %-12d   比值 %.3f'
            % ('合计', sc, sn, sc / sn))
        log('      %-10s %-12.5f %-12.5f' % ('cyc/点', sc / 128.0 * P_ITER,
                                            sn / 128.0 * P_ITER))
    log('')
    log('   ⇒ op 数比值 = 2.44×(D=2) / 2.46×(D=3)，**不是 2.0**：')
    log('      c3w 的 2.0 只数了 d2 链（12->6），漏掉 Cast（4~6 迭代）与 Gather/D 维+GatherMask（6~8 迭代）；')
    log('      Cast 一项占现状的 4/22 = 18%（D=2）、6/32 = 19%（D=3）。')
    log('')

    # ---------------------------------------------------------------- 每格
    log('-- 2. 逐格收益（保守 = 只有 d2 链减半；乐观 = 再加 Cast 消失 + Gather 减半）--')
    log('   c5 不在本表：它走 cells 臂、不按全量 n 扫，见 §3。')
    log('   nq/核 = ceil(m/B)；cyc/查询 由公开 µs 反解；算术占比 = rho*n/cyc')
    log('   %-4s %-3s %-7s %-4s %-7s %-9s %-11s %-9s'
        % ('格', 'D', 'n', 'm', 'nq/核', 'cyc/查询', 'd2链cyc', '算术占比'))
    for c in ('c3', 'c7', 'c8'):
        e = CELL[c]
        nq = math.ceil(e['m'] / e['B'])
        cyc = BASE_US[c] * F / nq
        e['nq'] = nq
        e['cyc'] = cyc
        chain = RHO * (1.0 if e['D'] == 2 else 8.0 / 6.0) * e['n']
        e['chain'] = chain
        cur, nat = iterations_per_128(e['D'])
        e['vec'] = e['n'] * sum(cur.values()) / 128.0 * P_ITER
        log('   %-4s %-3d %-7d %-4d %-7d %-9.0f %-11.0f %-9.1f%%'
            % (c, e['D'], e['n'], e['m'], nq, cyc, chain, 100 * chain / cyc))
    log('')
    log('   %-4s %-11s %-11s %-11s %-11s %-11s'
        % ('格', '保守 dcyc', '保守 µs', '保守 分', '乐观 dcyc', '乐观 µs'))
    res = {}
    for c in ('c3', 'c7', 'c8'):
        e = CELL[c]
        cur, nat = iterations_per_128(e['D'])
        dc = (cur['arith'] + cur['cmp'] - nat['arith'] - nat['cmp']) \
            / 128.0 * P_ITER * e['n']
        do = (cur['arith'] + cur['cmp'] + cur['cast'] + cur['gath']
              - nat['arith'] - nat['cmp'] - nat['gath']) / 128.0 * P_ITER * e['n']
        e['dc'], e['do'] = dc, do
        us_c = BASE_US[c] * (e['cyc'] - dc) / e['cyc']
        us_o = BASE_US[c] * (e['cyc'] - do) / e['cyc']
        s_c, r_c = score(us_c, TB[c])[0], score(us_c, TB[c])[1]
        s_o, r_o = score(us_o, TB[c])[0], score(us_o, TB[c])[1]
        s_0 = score(BASE_US[c], TB[c])[0]
        res[c] = (s_0, s_c, us_c, r_c, s_o, us_o, r_o)
        log('   %-4s %-11.0f %-11.3f %-11.2f %-11.0f %-11.3f'
            % (c, dc, us_c, s_c, do, us_o))
    log('')
    log('   逐格四步（比值 -> ÷ln1.5 -> +1 -> 100÷；比值<=1 封顶 100）：')
    log('   %-4s %-8s %-8s %-6s %-9s %-6s %-9s %-6s'
        % ('格', '现状µs', '现比值', '现分', '保守比值', '保守分', '乐观比值', '乐观分'))
    for c in ('c3', 'c7', 'c8'):
        s0, sc_, usc, rc, so, uso, ro = res[c]
        log('   %-4s %-8.3f %-8.4f %-6.2f %-9.4f %-6.2f %-9.4f %-6.2f'
            % (c, BASE_US[c], BASE_US[c] / TB[c], s0, rc, sc_, ro, so))
    log('')
    for tag, idx in (('保守', 1), ('乐观', 4)):
        dsum = sum(res[c][idx] - res[c][0] for c in ('c3', 'c7', 'c8'))
        log('   %s：三格分数增量合计 %+.3f ⇒ 均分 %+.3f（8 格等权，不含 c5）'
            % (tag, dsum, dsum / 8))
    log('')

    # ---------------------------------------------------------------- c3 的 m 敏感性
    log('-- 2b. c3 的 m 敏感性（m 未单测，直接改 nq 与 cyc/查询）--')
    log('   %-6s %-7s %-10s %-11s %-9s %-9s'
        % ('m', 'nq/核', 'cyc/查询', '向量 cyc', '向量占比', '保守 µs'))
    for m in (1280, 1500, 2048):
        nq = math.ceil(m / 40)
        cyc = 69.754 * F / nq
        cur, nat = iterations_per_128(2)
        vec = 16385 * sum(cur.values()) / 128.0 * P_ITER
        dc = (cur['arith'] + cur['cmp'] - nat['arith'] - nat['cmp']) \
            / 128.0 * P_ITER * 16385
        log('   %-6d %-7d %-10.0f %-11.0f %-9.1f%% %-9.3f'
            % (m, nq, cyc, vec, 100 * vec / cyc,
               69.754 * (cyc - dc) / cyc))
    log('')

    # ---------------------------------------------------------------- c5 参数化
    log('-- 3. c5 单独：它走 cells 臂（RadiusQueryCells），向量占比未知 ⇒ 只能给族 --')
    log('   已知：c5 = 266.638 µs，比值 3.957×，现分 %.2f' % score(266.638, TB['c5'])[0])
    log('   cells 臂每 slab 每查询的测试链 ≈ 15 条盒测/平方 + 1 条 Compares + 4 条 GatherMask')
    log('   ⇒ d2 相关部分占该链 15/21 ≈ 71%；Cast（L1468）按 slab 摊销，不按查询。')
    log('   %-8s %-11s %-11s %-11s %-11s'
        % ('向量占比', '保守省%', '保守µs', '乐观省%', '乐观µs'))
    for v in (0.3, 0.5, 0.7):
        dc = 0.5 * (15.0 / 21.0) * v
        do = 0.5 * v
        log('   %-8.1f %-11.1f %-11.3f %-11.1f %-11.3f'
            % (v, 100 * dc, 266.638 * (1 - dc), 100 * do, 266.638 * (1 - do)))
    log('')

    log('-- 4. 三个必须先说的下限/前提 --')
    log('   (a) 前提：half 的 1 次迭代与 float 的 1 次迭代**同价**。官方只给了容量')
    log('       （256 B/迭代），**没有给 cycle**。若半个迭代要 2 拍，本表全部归零。')
    log('   (b) c3 的 m 未单测：nq=38(m=1500) 与 nq=32(m=1280) 让 cyc/查询 差 19%。')
    log('       nq=32 才让「向量迭代 × P_iter」与实测 3930 cyc/查询对上（残差 8%）⇒')
    log('       m≈1280 的自洽性比 1500 好，但两者都在源码/台账的证据强度内。')
    log('   (c) 这些 µs 里没有扣精度修复的价：宽门 + 精确复核要多 ~2 条 op/128 点')
    log('       （见 HALF.md §3）')

    with io.open(os.path.join(HERE, 'benefit_out.txt'), 'w',
                 encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(OUT) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
