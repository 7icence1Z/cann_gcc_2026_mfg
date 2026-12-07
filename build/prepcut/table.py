# -*- coding: utf-8 -*-
# [v2568-prepcut] NOTES §6 Δ 预测表。m 逐格：c1=75、c7=77（取自 v2567-cap15 §1）
import math
LN15 = math.log(1.5)
sc = lambda t, tb: 100.0 / (1.0 + math.log(t / tb) / LN15)

# name: (tbest, body, prep, B_now, m, t_measured)
C = {
    "c1": (5.130, 0.184, 0.964, 12, 75, 6.693),
    "c7": (5.197, 0.236, 1.206, 11, 77, 7.217),
}


def t(B, body, prep, m):
    return 3.466 + 0.0812 * B + body * math.ceil(m / B) + prep


base = {k: sc(v[5], v[0]) for k, v in C.items()}
print("== 机身式自洽复现 ==")
for k, (tb, body, prep, Bn, m, tm) in C.items():
    tv = t(Bn, body, prep, m)
    print("  %s m=%d B=%2d model=%.4f measured=%.4f err=%+.4f" % (k, m, Bn, tv, tm, tv - tm))
print("  基线分 c1=%.3f c7=%.3f" % (base["c1"], base["c7"]))
print()

rows = [
    ("基线（实测）",                (0.964, 12), (1.206, 11)),
    ("A 诚实上限 −0.13（B 不动）",   (0.834, 12), (1.076, 11)),
    ("A −0.13 ＋ B 重标定 15/13",    (0.834, 15), (1.076, 13)),
    ("B 唯一干净项 −0.03 ＋ B",      (0.934, 15), (1.176, 13)),
    ("C 绝对地板 prep=0（B 不动）",  (0.000, 12), (0.000, 11)),
    ("C prep=0 ＋ B 重标定 15/13",   (0.000, 15), (0.000, 13)),
]
print("| 情景 | c1 prep' | c1 B | **c1 t** | c1 分 | c1 Δ | c7 prep' | c7 B | **c7 t** | c7 分 | c7 Δ | 八格均分 Δ |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
for tag, (p1, b1), (p7, b7) in rows:
    t1, t7 = t(b1, C["c1"][1], p1, 75), t(b7, C["c7"][1], p7, 77)
    s1, s7 = sc(t1, C["c1"][0]), sc(t7, C["c7"][0])
    d1, d7 = s1 - base["c1"], s7 - base["c7"]
    f = lambda x: "—" if abs(x) < 0.005 else "%+.2f" % x
    avg = (d1 + d7) / 8.0
    print("| %s | %.3f | %d | **%.4f** | %.2f | %s | %.3f | %d | **%.4f** | %.2f | %s | **%s** |" % (
        tag, p1, b1, t1, s1, f(d1), p7, b7, t7, s7, f(d7), "—" if abs(avg) < 0.0005 else "%+.3f" % avg))

print()
print("== c7 (m=77) B 全扫，确认 B=13 是离散最优 ==")
for B in range(10, 21):
    tv = t(B, 0.236, 1.206, 77)
    print("   B=%2d ceil=%d t=%.4f 分=%.2f%s" % (B, math.ceil(77 / B), tv, sc(tv, 5.197),
                                                "  <==最优" if B == 13 else ""))
print("== c1 (m=75) B 全扫，确认 B=15 是离散最优 ==")
for B in range(10, 21):
    tv = t(B, 0.184, 0.964, 75)
    print("   B=%2d ceil=%d t=%.4f 分=%.2f%s" % (B, math.ceil(75 / B), tv, sc(tv, 5.130),
                                                "  <==最优" if B == 15 else ""))
