# -*- coding: utf-8 -*-
"""V1 附加证据：r2 的"唯一变量"等价性扫描。

断言两件事：
  1) 对**所有** r >= 2^-75（=2.646e-23）的 fp32，新旧 r2 逐位相同
     （理由：float 乘是正确舍入，double 精确积再舍入到 float 是同一个结果）；
  2) r > 0 时新 r2 恒 > 0（= denorm_min 1.401298464e-45f）；r <= 0 时新 r2 严格为 0。
扫描范围：正 fp32 全指数域 0..127（r < 1.0，**穷举**，1.07e9 个），
          exp 128..254 与负号随机抽样 4e7 个（那一段不可能下溢，只需抽样）。
"""
import numpy as np

FLT_TRUE_MIN = np.float32(1.401298464e-45)


def new_r2(r):
    with np.errstate(over='ignore', invalid='ignore'):
        r2d = np.float64(r) * np.float64(r)
        r2f = np.where(r > 0, np.float32(r2d), np.float32(0.0))
    return np.where((r > 0) & ~(r2f > 0), FLT_TRUE_MIN, r2f)


def one_chunk(u, stats):
    r = u.view(np.float32)
    with np.errstate(over='ignore', invalid='ignore'):
        # v115 的原文：r2 = (r > 0.0f) ? (r * r) : 0.0f
        old = np.where(r > 0, np.float32(r * r), np.float32(0.0))
        new = new_r2(r)
    same = (old == new) | (np.isnan(old) & np.isnan(new))
    diff = ~same
    n_diff = int(diff.sum())
    if n_diff:
        rd = r[diff]
        stats['n_diff'] += n_diff
        stats['max_r_diff'] = max(stats['max_r_diff'], float(rd.max()))
        stats['n_zero_old'] += int((old[diff] == 0).sum())
    # 不变式
    bad = int(((r > 0) & ~(new > 0)).sum()) + int(((r <= 0) & (new != 0)).sum())
    stats['invariant_bad'] += bad
    if n_diff > stats['n_diff'] and False:
        pass


def main():
    stats = dict(n_diff=0, max_r_diff=0.0, n_zero_old=0, invariant_bad=0, n_scan=0)
    # ---- 穷举：exp 0..127（含 denorm 与 r < 1.0），正号；分块连续、不重叠
    CH = 1 << 24
    for start in range(0, 128 << 23, CH):
        u = np.arange(start, start + CH, dtype=np.uint32)
        stats['n_scan'] += u.size
        one_chunk(u, stats)
    exhaustive = stats['n_scan']
    # ---- 抽样：exp 128..254 与负号
    rng = np.random.default_rng(20261117)
    for _ in range(3):
        u = rng.integers(128 << 23, 255 << 23, size=1 << 24, dtype=np.uint32)
        stats['n_scan'] += u.size
        one_chunk(u, stats)
        un = (u | np.uint32(0x80000000))
        stats['n_scan'] += un.size
        one_chunk(un, stats)
    print('扫描点数            = %d（其中 exp<=127 穷举 %d 个）' % (stats['n_scan'], exhaustive))
    print('新旧 r2 不同的点数   = %d' % stats['n_diff'])
    print('  差异集合里 old==0  = %d' % stats['n_zero_old'])
    print('  差异集合 max(r)    = %.17g  (= 2^-75 = %s)' % (stats['max_r_diff'], 2.0 ** -75))
    print('  解析预期：{0 < r <= 2^-75 的 fp32} = 52*2^23+1-1 = 436207616')
    print('  ⇒ 差异集合 = %s' % ('{0 < r <= 2^-75}' if stats['n_diff'] == 436207616 else '未对上解析预期'))
    print('不变式违例（r>0 而 r2==0，或 r<=0 而 r2!=0）= %d' % stats['invariant_bad'])
    return 0 if (stats['n_diff'] == 436207616 and stats['n_diff'] == stats['n_zero_old']
                 and stats['invariant_bad'] == 0
                 and stats['max_r_diff'] <= 2.0 ** -75) else 1


if __name__ == '__main__':
    raise SystemExit(main())
