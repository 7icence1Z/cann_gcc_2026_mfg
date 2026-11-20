# -*- coding: utf-8 -*-
"""自查新语义格 scanidx：与同参数的 scan 格逐查询「同一个集合、只有槽内顺序不同」。"""
import sys
sys.path.insert(0, 'tools')
import numpy as np
import radius_ref as R


def slots(out, k):
    """按查询切槽：(m, k) 的两行视图。"""
    E = out.shape[1] // k
    return out.reshape(2, E, k)


bad_set = bad_row0 = bad_fill = bad_sorted = 0
diff_order_q = same_order_q = 0
tot_q = 0
for seed in range(1, 41):
    case = R.gen_case(seed, 60, 23, d=3, bx=2, by=2, k=6, r=0.6)
    k = int(case.k)
    for jf in ('global', 'local'):
        a = R.golden(case, dict(window='wrap', excl='attrlocal', jframe=jf,
                                order='scan'))
        b = R.golden(case, dict(window='wrap', excl='attrlocal', jframe=jf,
                                order='scanidx'))
        assert a.shape == b.shape
        sa, sb = slots(a, k), slots(b, k)
        # row0 必须完全一致
        if not np.array_equal(sa[0], sb[0]):
            bad_row0 += 1
        for q in range(sa.shape[1]):
            ra, rb = sa[1][q], sb[1][q]
            fin_a = ra[ra >= 0]
            fin_b = rb[rb >= 0]
            # 填充数一致 + 集合一致（排序后相等）
            if fin_a.size != fin_b.size:
                bad_fill += 1
                continue
            if not np.array_equal(np.sort(fin_a), np.sort(fin_b)):
                bad_set += 1
                continue
            # scanidx 必须已是升序
            if fin_b.size > 1 and not np.all(np.diff(fin_b) > 0):
                bad_sorted += 1
            tot_q += 1
            if not np.array_equal(ra, rb):
                diff_order_q += 1
            else:
                same_order_q += 1

print('seed 1..40, bx=by=2, k=6, jframe in {global,local}')
print('  查询数(参与统计)      =', tot_q)
print('  row0 不一致的用例数   =', bad_row0,   '(必须 0)')
print('  填充数不一致          =', bad_fill,   '(必须 0)')
print('  命中集合不一致        =', bad_set,    '(必须 0)')
print('  scanidx 输出非升序    =', bad_sorted, '(必须 0)')
print('  两格槽内顺序不同的查询 =', diff_order_q)
print('  两格槽内顺序相同的查询 =', same_order_q)
assert bad_row0 == 0 and bad_fill == 0 and bad_set == 0 and bad_sorted == 0
assert diff_order_q > 0, 'scanidx 与 scan 从无差别 ⇒ 新格等价于旧格，没意义'
print('RESULT: PASS  scanidx = 同一集合 + 槽内升序（且与 scan 格在多数查询上真的不同）')
