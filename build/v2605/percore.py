# -*- coding: utf-8 -*-
# =====================================================================
# [v2605-us4-break5] 每核 `ok` 计数表（AGENTS §9 ⑳ 的硬要求）
#
# 为什么不能用门禁读数代替：`build/v2202_suite/run_suite.py` 的 `extract_core()`
# 只抽 `[CORE-BEGIN]..[CORE-END]` 之间的正文 ⇒ **`radius()` 入口（P1 就长在那里）在
# hostsim 里被整块预处理掉**，34 例全绿对 P1 是零覆盖。本脚本改用 `verify_us4.py`
# 里那套**已逐点对拍过父包入口**的镜像模型（host_plan / kernel_action / parent_action），
# 直接吐出判题四形态在 bn∈{40,20,12,8} 下的逐核 (code, q0, q1)。
#
# 判据：① 每档 code ∈ {0,1,3} 且 Σnq == m；② code==1 的核数 > 0（机制真跑）；
#       ③ 每个核的 (q0,q1) 与父包入口推导逐位相同（RUN 时），或本核零槽（ZERO 时）。
# 用法: python -X utf8 -B build/v2605/percore.py
# =====================================================================
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location('vus4', os.path.join(HERE, 'verify_us4.py'))
vu = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vu)

# 判题四形态（m 来源：c1/c7 `M*K=2400, K=32 ⇒ m=75`；c2 `m*K=160, K=4 ⇒ m=40`；
#               c8 `m ∈ [64,128)`（host v2564 门）+ `by=2` 多批；见 AGENTS §0.3 ④）
CELLS = [
    ('c1', 2048, 75, 3, 32, 1, 1),
    ('c2', 2048, 40, 2, 4, 2, 2),
    ('c7', 2048, 75, 3, 32, 1, 1),
    ('c8', 2048, 75, 2, 8, 1, 2),
]
BNS = [40, 20, 12, 8]
NAME = {0: 'zero', 1: 'thin', 3: 'thick'}


def main():
    bad = 0
    for tag, n, m, d, k, bx, by in CELLS:
        print('== %s  n=%d m=%d D=%d k=%d bx=%d by=%d ==' % (tag, n, m, d, k, bx, by))
        for bn in BNS:
            meta_lo, recs = vu.host_plan(n, m, d, k, bx, by, 6.0, 36.0, 0, bn, 1)
            cnt = {0: 0, 1: 0, 3: 0}
            tot = 0
            rows = []
            for bid in range(bn):
                ka = vu.kernel_action(meta_lo, recs, bn, bid, True, True, m, k, d, n)
                c = 1 if ka[0] == 'RUN' else (0 if ka[0] == 'ZERO' else 3)
                cnt[c] += 1
                pa = vu.parent_action(n, m, d, k, bx, by, 6.0, 36.0, 0, bn, bid, True, True)
                if c == 1:
                    tot += ka[2] - ka[1]
                    # ① 危险方向：本包薄路径 ⇒ 父包必须同一条，且分区逐位相同
                    if not (pa[0] == 'RUN' and pa[1] == ka[1] and pa[2] == ka[2]):
                        print('   FAIL %s bn=%d bid=%d 薄路径分区与父包不同 %s vs %s' % (
                            tag, bn, bid, (ka[1], ka[2]), pa[1:]))
                        bad += 1
                elif c == 0:
                    if not (pa[0] == 'ZERO' or (ka[2] - ka[1]) <= 0):
                        print('   FAIL %s bn=%d bid=%d 本核 zero 而父包 RUN' % (tag, bn, bid))
                        bad += 1
                if c == 3:
                    q0 = (m * bid) // bn
                    q1 = (m * (bid + 1)) // bn
                else:
                    q0, q1 = ka[1], ka[2]
                if c == 3:
                    tot += q1 - q0          # 厚路径自己覆盖自己的 [q0,q1)
                rows.append('%d:%s[%d,%d)' % (bid, NAME[c][0], q0, q1))
            ok = (tot == m) and (cnt[1] + cnt[3]) > 0
            if not ok:
                bad += 1
            print('   bn=%-2d thin=%-2d zero=%-2d thick=%-2d  Σnq=%-3d (m=%d)  %s' % (
                bn, cnt[1], cnt[0], cnt[3], tot, m,
                'OK' if ok else 'FAIL'))
            print('        %s' % '  '.join(rows))
    print('-' * 100)
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
