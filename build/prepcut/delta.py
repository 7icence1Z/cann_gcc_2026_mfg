# -*- coding: utf-8 -*-
# [v2568-prepcut] Δ 折算：四步计分（比值 → ÷0.405465 → +1 → 100÷）
# 机身式：t = t0(B) + prep + body*ceil(m/B)，t0(B) = 3.466 + 0.0812*B (B <= 20)
# 四分实测点（lead 给的判题机反解）：c1 6.693 / c7 7.217，body 0.184 / 0.236，prep 0.964 / 1.206
import math

LN15 = math.log(1.5)  # 0.4054651081081644


def score(t, tbest):
    return 100.0 / (1.0 + math.log(t / tbest) / LN15)


def t_model(B, body, prep, m=75):
    return 3.466 + 0.0812 * B + body * math.ceil(m / B) + prep


CELLS = [
    # name, tbest, body, prep, B_now, B_pred(the task's), t_now(measured)
    ("c1", 5.130, 0.184, 0.964, 12, 15, 6.693),
    ("c7", 5.197, 0.236, 1.206, 11, 13, 7.217),
]

print("== 0. 机身式自洽复现（误差须 < 0.001 us）==")
for nm, tb, body, prep, Bn, Bp, tmeas in CELLS:
    t = t_model(Bn, body, prep)
    print("  %s B=%2d  model=%.4f  measured=%.4f  err=%+.4f" % (nm, Bn, t, tmeas, t - tmeas))

print()
print("== 1. 基线分（用实测 t，不用机身式）==")
base = {}
for nm, tb, body, prep, Bn, Bp, tmeas in CELLS:
    base[nm] = score(tmeas, tb)
    print("  %s  t=%.3f  tbest=%.3f  ratio=%.4f  score=%.3f" % (nm, tmeas, tb, tmeas / tb, base[nm]))
avg_base = (base["c1"] + base["c7"]) / 2.0
print("  c1/c7 均分 = %.3f" % avg_base)

# 情景：prep 削减量
SCEN = [
    ("A 诚实上限  -0.13 us（全 prep 13%）", 0.13),
    ("B 唯一干净项 -0.03 us（种子 8->4）", 0.03),
    ("C 绝对地板  prep'=0（全免，不可能）", None),
]

for tag, cut in SCEN:
    print()
    print("== %s ==" % tag)
    tot = 0.0
    for nm, tb, body, prep, Bn, Bp, tmeas in CELLS:
        pp = 0.0 if cut is None else prep - cut
        # (a) 纯 prep 效应：B 不动
        ta = t_model(Bn, body, pp)
        # (b) 按任务书给的 B 重标定
        tbb = t_model(Bp, body, pp)
        sa, sb = score(ta, tb), score(tbb, tb)
        d = sb - base[nm]
        tot += d
        print("  %s  prep: %.3f -> %.3f" % (nm, prep, pp))
        print("      B=%2d(现)  t=%.4f  score=%.3f  d=%+.3f" % (Bn, ta, sa, sa - base[nm]))
        print("      B=%2d(任务) t=%.4f  score=%.3f  d=%+.3f" % (Bp, tbb, sb, d))
    print("  => 八格均分增量（B 重标定口径）= %+.3f  (门槛 +0.50)" % (tot / 8.0))

print()
print("== 2. 只把 B 从 12/11 挪到 15/13（不动 prep，另一条变量）==")
tot = 0.0
for nm, tb, body, prep, Bn, Bp, tmeas in CELLS:
    t = t_model(Bp, body, prep)
    d = score(t, tb) - base[nm]
    tot += d
    print("  %s  t=%.4f  score=%.3f  d=%+.3f" % (nm, t, score(t, tb), d))
print("  => 八格均分增量 = %+.3f" % (tot / 8.0))
