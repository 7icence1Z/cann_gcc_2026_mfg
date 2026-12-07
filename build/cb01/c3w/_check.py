# -*- coding: utf-8 -*-
# c3w 自查：把 REPORT.md 里每一个头条数字重算一遍，只输出偏差 > 0.6% 的项。
import math
F = 1.803e9            # Hz, 判题机峰频
B = 40                 # blockDim (c3)
M = 1250               # 查询数
K = 64                 # 槽/查询（点估计）
T940 = 69.754e-6       # v940-c2vec 判题 c3
T1460 = 70.486e-6      # v1460-gmask 判题 c3
TBEST = 32.367e-6      # tbest(c3)
CYC = T940 * F         # 每核 cycle
NQ = M / B
NQMAX = -(-M // B)
SLOT = M * K / B

def sc(t, tb=TBEST):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))

rows = []
def ck(name, mine, ref, tol=0.006):
    d = abs(mine - ref) / max(abs(ref), 1e-12)
    rows.append((name, mine, ref, d, d <= tol))

ck("每核 cycle = T*F", CYC, 125766, 1e-3)
ck("每查询(平均列) = CYC/31.25", CYC / NQ, 4024.5, 1e-3)
ck("每查询(临界路径) = CYC/32", CYC / NQMAX, 3930, 1e-3)
ck("机身(临界) = (CYC-t0)/32", (CYC - 6.633e-6 * F) / NQMAX, 3556.5, 1e-3)
ck("t0 改写=383", 6.633e-6 * F / NQ, 383, 1e-3)

# 主表
it = {"① 逐命中 64x19": 64 * 19, "② 扫描": 979, "③ 前导": 220,
      "④ 造表(1024*9.95/31.25)": 1024 * 9.95 / NQ, "⑤ 落盘(177)": 30720 / (400e9 / B) * F / NQ,
      "⑥ 入口": 383}
s = sum(it.values())
ck("④ 造表 cycle/查询", it["④ 造表(1024*9.95/31.25)"], 326)
ck("⑤ 落盘 cycle/查询", it["⑤ 落盘(177)"], 177)
ck("① 逐命中", it["① 逐命中 64x19"], 1216)
ck("六项之和", s, 3301, 1e-3)
ck("残差 ⑦ = 4024.5 - 六项", CYC / NQ - s, 723, 1e-3)
ck("⑦ 占预算", (CYC / NQ - s) / (CYC / NQ), 0.180, 1e-3)

# 目标与达标口径
ck("48.55 µs 的 cycle", 48.55e-6 * F, 87536, 1e-3)
ck("需要减的 cycle", CYC - 48.55e-6 * F, 38230, 1e-3)
ck("需要减的比例", 1 - 48.55e-6 / T940, 0.3040, 1e-3)
ck("48.55 / tbest", 48.55e-6 / TBEST, 1.5000, 1e-3)
ck("48.55 的单格分", sc(48.55e-6), 50.0, 1e-3)
ck("v940 的单格分", sc(T940), 34.53, 2e-3)
ck("v1460 的单格分", sc(T1460), 34.25, 2e-3)
ck("+单格 / 8 = 均分(940)", (sc(48.55e-6) - sc(T940)) / 8, 1.93, 0.01)
ck("+单格 / 8 = 均分(1460)", (sc(48.55e-6) - sc(T1460)) / 8, 1.97, 0.01)
ck("1.5x 线(v940)", T940 / 1.5, 46.50e-6, 1e-3)
ck("1.5x 线(v1460)", T1460 / 1.5, 46.99e-6, 1e-3)
ck("73.6->48.55 的削减", 1 - 48.55 / 73.6, 0.3400, 1e-3)
ck("69.754->48.55 的削减", 1 - 48.55 / 69.754, 0.3040, 1e-3)

# ① 归零的两种口径
ck("①归零(临界) µs", (CYC - 32 * 1216) / F * 1e6, 48.17, 2e-3)
ck("①归零(平均) µs", T940 * (CYC / NQ - 1216) / (CYC / NQ) * 1e6, 48.68, 2e-3)
ck("需要的 cycle/查询(平均)", (T940 - 48.55e-6) * F / NQ, 1223, 1e-3)
ck("需要的 cycle/查询(临界)", (T940 - 48.55e-6) * F / NQMAX, 1195, 1e-3)

# C3AFTER 反证
num = 6 * 2048 * 8
ck("C3AFTER 分子 96*1024", num, 98304, 1e-9)
ck("分子 x 0.0156", num * 0.0156, 1536, 1e-3)
ck("分母 125766/37.5", CYC / 37.5, 3354, 1e-3)
ck("65.6%", 1536 / 2341, 0.6561, 1e-3)
corr = 1536 * (0.036 / 0.0156) * (2.07 / 8)
ck("C3AFTER 分子按三处口径修正", corr, 917, 0.01)
ck("917 vs 979 的差", abs(corr - 979) / 979, 0.067, 0.02)
ck("扫描占预算", 979 / (CYC / NQ), 0.243, 1e-3)

# tbest 侧
tb = TBEST * F
ck("tbest cycle/核", tb, 58358, 1e-3)
ck("tbest cycle/查询", tb / NQ, 1867, 1e-3)
ck("tbest 车道占比", 979 / (tb / NQ), 0.524, 2e-3)
ck("tbest 非车道余量", tb / NQ - 979 - 177, 711, 1e-3)
ck("tbest 逐命中上界", (tb / NQ - 979 - 177) / 64, 11.1, 0.01)
ck("我们/ tbest", T940 / TBEST, 2.155, 1e-3)

# 计价律交点
ck("73/0.036", 73 / 0.036, 2027.8, 1e-3)
ck("0.036*2048", 0.036 * 2048, 73.728, 1e-3)
ck("UB 512B/231.5 = 2.2", 512 / 231.5, 2.212, 2e-3)
ck("2.2/64 = 0.0344", (512 / 231.5) / 64, 0.036, 0.05)
ck("52B/点 x 4239", 52 * 4239 / 231.5, 952, 0.01)

bad = [r for r in rows if not r[4]]
print("checked %d, failed %d" % (len(rows), len(bad)))
for n, a, b, d, ok in rows:
    print("%s %-34s mine=%-12.4f ref=%-12.4f dev=%.3f%%" % ("OK  " if ok else "FAIL", n, a, b, d * 100))
print("\nitem table (cycle/query, avg col 4024.5):")
for k2, v in it.items():
    print("  %-28s %8.1f  %5.1f%%" % (k2, v, v / (CYC / NQ) * 100))
print("  %-28s %8.1f  %5.1f%%" % ("⑦ 残差", CYC / NQ - s, (CYC / NQ - s) / (CYC / NQ) * 100))
print("  %-28s %8.1f" % ("Σ", CYC / NQ))
print("\nper-core µs:", {k2: round(v * NQ / F * 1e6, 2) for k2, v in it.items()},
      "⑦=", round((CYC / NQ - s) * NQ / F * 1e6, 2))
